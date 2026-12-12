#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <esp_task_wdt.h>
#include "config.h"

const char *prefix="aquavision/";
WiFiClient network;
PubSubClient mqtt(network);
char bootId[17], hostSession[24]="";
uint32_t lastSeq=0;
portMUX_TYPE sharedMux=portMUX_INITIALIZER_UNLOCKED;
portMUX_TYPE isrMux=portMUX_INITIALIZER_UNLOCKED;
volatile uint32_t echoRise=0, echoWidth=0, echoCount=0, pulseCount=0;
struct Intent {
  bool open=false, remoteStop=false, ack=false, link=false;
  int target=-1, fillSlot=-1;
  uint32_t heartbeat=0, command=0;
};
struct Reading {
  float pressure=NAN, distance=NAN;
  uint32_t pulses=0;
  bool present=false, estop=true, valve=false, motor=false, obstruction=false;
  int slot=-1;
  const char *fault="Power-on acknowledgement required";
};
Intent requestState;
Reading telemetry;

void IRAM_ATTR onPulse(){
  portENTER_CRITICAL_ISR(&isrMux);
  ++pulseCount;
  portEXIT_CRITICAL_ISR(&isrMux);
}
void IRAM_ATTR onEcho(){
  uint32_t now=micros();
  portENTER_CRITICAL_ISR(&isrMux);
  if(digitalRead(PIN_ECHO)) echoRise=now;
  else { echoWidth=now-echoRise; ++echoCount; }
  portEXIT_CRITICAL_ISR(&isrMux);
}
void safetyLoop(void*){
  ESP_ERROR_CHECK(esp_task_wdt_add(nullptr));
  Reading r;
  uint32_t ping=0, consumedEcho=0, pressureAt=0, lastPulseAt=0, fillAt=0, moveAt=0, closedAt=0;
  bool awaiting=false, fullInhibit=false;
  for(;;){
    uint32_t now=millis(),count,width,echo;
    portENTER_CRITICAL(&isrMux);
    count=pulseCount; width=echoWidth; echo=echoCount;
    portEXIT_CRITICAL(&isrMux);
    bool pulse=count!=r.pulses;
    if(pulse) lastPulseAt=now;
    r.pulses=count;
    if(awaiting && echo!=consumedEcho){
      float d=width*.01715f;
      r.distance=(width>=100 && d>=MIN_DISTANCE_CM && d<=EMPTY_CM+5)?d:NAN;
      awaiting=false;
    } else if(awaiting && now-ping>35){ r.distance=NAN; awaiting=false; }
    if(now-ping>=ULTRASONIC_MS){
      consumedEcho=echo; ping=now; awaiting=true;
      digitalWrite(PIN_TRIG,HIGH); delayMicroseconds(10); digitalWrite(PIN_TRIG,LOW);
    }
    if(now-pressureAt>=50){
      uint32_t mv=analogReadMilliVolts(PIN_PRESSURE);
      r.pressure=(mv>=ADC_ZERO_MV-50 && mv<=ADC_ZERO_MV+ADC_SPAN_MV+50)?
        max(0.f,(mv-ADC_ZERO_MV)*PRESSURE_SPAN_KPA/ADC_SPAN_MV):NAN;
      pressureAt=now;
    }
    r.estop=digitalRead(PIN_ESTOP)==HIGH;
    r.present=digitalRead(PIN_PRESENCE)==HIGH;
    int indexes=0;
    r.slot=-1;
    for(int i=0;i<3;i++) if(digitalRead(INDEX_PINS[i])){r.slot=i;++indexes;}
    Intent intent;
    portENTER_CRITICAL(&sharedMux);
    intent=requestState; requestState.ack=false;
    portEXIT_CRITICAL(&sharedMux);
    bool heartbeat=intent.link && intent.heartbeat && now-intent.heartbeat<LEASE_MS;
    bool lease=heartbeat && intent.command && now-intent.command<LEASE_MS;
    if(intent.ack && !r.estop && heartbeat && !intent.open && intent.target<0 && !r.valve && !r.motor && indexes<=1){
      r.fault=""; r.obstruction=false;
    }
    if(r.estop || intent.remoteStop) r.fault="Emergency stop engaged";
    else if(!heartbeat) r.fault="Heartbeat or connection lost";
    else if((r.valve||r.motor) && !lease) r.fault="Actuator command expired";
    if(indexes>1){r.fault="Conflicting position switches";r.obstruction=true;r.slot=-1;}
    if(r.valve && (!r.present || r.slot!=intent.fillSlot)) r.fault="Bucket removed or position lost";
    if(r.valve && (!isfinite(r.distance) || !isfinite(r.pressure))) r.fault="Invalid local sensor";
    if(r.valve && now-fillAt>MAX_FILL_MS) r.fault="Maximum local fill time";
    if(r.valve && now-fillAt>NO_FLOW_MS && now-lastPulseAt>NO_FLOW_MS) r.fault="No flow with valve open";
    if(!r.valve && pulse && now-closedAt>1400) r.fault="Unexpected flow with valve closed";
    if(r.motor && now-moveAt>MAX_MOVE_MS){ r.fault="Conveyor position timeout"; r.obstruction=true; }
    if(intent.open && intent.target>=0) r.fault="Conflicting actuator requests";
    if(!intent.open) fullInhibit=false;
    if(r.valve && (r.distance<=FULL_CM || r.pressure<MIN_PRESSURE_KPA)) fullInhibit=true;
    bool enable=lease && !r.fault[0] && !r.estop;
    bool valve=enable && intent.open && !fullInhibit && !r.motor && intent.target<0 &&
      r.present && r.slot>=0 && r.slot==intent.fillSlot && isfinite(r.distance) &&
      r.distance>FULL_CM && r.distance<=EMPTY_CM+5 && r.pressure>=MIN_PRESSURE_KPA;
    bool motor=enable && !intent.open && !r.valve && intent.target>=0 && intent.target!=r.slot &&
      now-lastPulseAt>1400 && now-closedAt>1400;
    if(valve && !r.valve) fillAt=now;
    if(!valve && r.valve) closedAt=now;
    if(motor && !r.motor) moveAt=now;
    if(!valve) digitalWrite(PIN_VALVE,LOW);
    if(!motor) digitalWrite(PIN_MOTOR,LOW);
    if(valve) digitalWrite(PIN_VALVE,HIGH);
    if(motor) digitalWrite(PIN_MOTOR,HIGH);
    r.valve=valve; r.motor=motor;
    portENTER_CRITICAL(&sharedMux);
    telemetry=r;
    portEXIT_CRITICAL(&sharedMux);
    esp_task_wdt_reset();
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

void publishDoc(const char* suffix,JsonDocument &doc){
  char topic[72],buffer[420];
  snprintf(topic,sizeof(topic),"%s%s",prefix,suffix);
  doc["boot"]=bootId;
  doc["ts_ms"]=millis();
  size_t n=serializeJson(doc,buffer,sizeof(buffer));
  mqtt.publish(topic,(const uint8_t*)buffer,n,false);
}

void message(char* topic,byte* payload,unsigned int length){
  if(length>500) return;
  JsonDocument d;
  if(deserializeJson(d,payload,length) || strcmp(d["boot"]|"",bootId)) return;
  const char* session=d["session"]|"";
  if(strlen(session)!=16 || !d["seq"].is<uint32_t>() || !d["ref_ms"].is<uint32_t>()) return;
  const uint32_t now=millis(), seq=d["seq"], ref=d["ref_ms"];
  if(now-ref>LEASE_MS) return;
  if(!strcmp(topic,"aquavision/system/heartbeat")){
    bool changed=strcmp(session,hostSession)!=0;
    if(!changed && seq<=lastSeq) return;
    strlcpy(hostSession,session,sizeof(hostSession)); lastSeq=seq;
    portENTER_CRITICAL(&sharedMux);
    if(changed){
      requestState.open=false; requestState.target=-1; requestState.command=0;
      requestState.remoteStop=true;
    }
    requestState.heartbeat=now;
    portEXIT_CRITICAL(&sharedMux);
    return;
  }
  if(strcmp(session,hostSession) || seq<=lastSeq) return;
  lastSeq=seq;
  bool valid=false;
  if(!strcmp(topic,"aquavision/command/emergency_stop") && d["engaged"].is<bool>()){
    bool engaged=d["engaged"];
    portENTER_CRITICAL(&sharedMux);
    requestState.remoteStop=engaged; requestState.ack=!engaged;
    requestState.open=false; requestState.target=-1; requestState.command=now;
    portEXIT_CRITICAL(&sharedMux);
    valid=true;
  } else if(!strcmp(topic,"aquavision/command/valve") || !strcmp(topic,"aquavision/command/conveyor")){
    bool open=d["open"]|false;
    int target=d["target"].isNull()?-1:d["target"].as<int>(), slot=d["slot"]|-1;
    valid=d["open"].is<bool>() && d["slot"].is<int>() && slot>=0 && slot<3 &&
      d["target"].is<JsonVariant>() && (d["target"].isNull() || (d["target"].is<int>() && target>=0 && target<3)) &&
      !(open && target>=0);
    portENTER_CRITICAL(&sharedMux);
    if((open || target>=0) && (telemetry.fault[0] || telemetry.estop)) valid=false;
    requestState.open=valid && open; requestState.target=valid?target:-1;
    requestState.fillSlot=slot; requestState.command=valid?now:0;
    portEXIT_CRITICAL(&sharedMux);
  }
  JsonDocument ack;
  ack["seq"]=seq;ack["session"]=session;ack["ok"]=valid;
  publishDoc("system/ack",ack);
}

void publishReadings(){
  Reading r;
  portENTER_CRITICAL(&sharedMux); r=telemetry; portEXIT_CRITICAL(&sharedMux);
  JsonDocument d;
  d["online"]=true; d["estop"]=r.estop; d["valve"]=r.valve; d["fault"]=r.fault;
  publishDoc("telemetry/status",d);
  d.clear(); d["value"]=r.pressure; publishDoc("telemetry/pressure",d);
  d.clear(); d["value"]=r.distance; publishDoc("telemetry/distance",d);
  d.clear(); d["pulses"]=r.pulses; publishDoc("telemetry/flow",d);
  d.clear(); d["present"]=r.present; publishDoc("telemetry/bucket_presence",d);
  d.clear(); if(r.slot>=0)d["slot"]=r.slot; else d["slot"]=nullptr;
  d["moving"]=r.motor; d["obstruction"]=r.obstruction; publishDoc("telemetry/motor",d);
  static const char *previous=nullptr;
  if(previous!=r.fault){
    Serial.printf("Controller: %s\n",r.fault[0]?r.fault:"ready");
    if(r.fault[0]){d.clear(); d["reason"]=r.fault; publishDoc("system/fault",d);}
    previous=r.fault;
  }
}

void setup(){
  pinMode(PIN_VALVE,OUTPUT); digitalWrite(PIN_VALVE,LOW);
  pinMode(PIN_MOTOR,OUTPUT); digitalWrite(PIN_MOTOR,LOW);
  pinMode(PIN_TRIG,OUTPUT); digitalWrite(PIN_TRIG,LOW);
  pinMode(PIN_ECHO,INPUT); pinMode(PIN_PRESSURE,INPUT); pinMode(PIN_FLOW,INPUT_PULLUP);
  pinMode(PIN_PRESENCE,INPUT_PULLDOWN); pinMode(PIN_ESTOP,INPUT_PULLUP);
  for(int p:INDEX_PINS) pinMode(p,INPUT_PULLDOWN);
  Serial.begin(115200);
  analogSetPinAttenuation(PIN_PRESSURE,ADC_11db);
  attachInterrupt(PIN_FLOW,onPulse,RISING); attachInterrupt(PIN_ECHO,onEcho,CHANGE);
  esp_task_wdt_config_t wdt={.timeout_ms=3000,.idle_core_mask=0,.trigger_panic=true};
  if(esp_task_wdt_status(nullptr)==ESP_ERR_INVALID_STATE) ESP_ERROR_CHECK(esp_task_wdt_init(&wdt));
  else ESP_ERROR_CHECK(esp_task_wdt_reconfigure(&wdt));
  xTaskCreatePinnedToCore(safetyLoop,"local-safety",4096,nullptr,4,nullptr,1);
  snprintf(bootId,sizeof(bootId),"%08lx%08lx",(unsigned long)esp_random(),(unsigned long)esp_random());
  WiFi.mode(WIFI_STA); WiFi.setAutoReconnect(true);
  if(strlen(WIFI_SSID)) WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
  mqtt.setServer(MQTT_HOST,MQTT_PORT); mqtt.setCallback(message);
  mqtt.setSocketTimeout(1); mqtt.setKeepAlive(5); mqtt.setBufferSize(600);
}
void loop(){
  static uint32_t attempted=0,sent=0;
  uint32_t now=millis();
  if(WiFi.status()==WL_CONNECTED && !mqtt.connected() && now-attempted>2500){
    attempted=now;
    if(mqtt.connect("aquavision-controller",MQTT_USER,MQTT_PASS,"aquavision/telemetry/status",1,true,"{\"online\":false}")){
      hostSession[0]=0; lastSeq=0;
      // Replace the retained offline Will. Live control still needs all fresh topics.
      Reading observed;
      portENTER_CRITICAL(&sharedMux); observed=telemetry; portEXIT_CRITICAL(&sharedMux);
      char birth[210];
      snprintf(birth,sizeof(birth),"{\"online\":true,\"boot\":\"%s\",\"ts_ms\":%lu,\"estop\":%s,\"valve\":%s,\"fault\":\"%s\"}",bootId,(unsigned long)millis(),observed.estop?"true":"false",observed.valve?"true":"false",observed.fault);
      mqtt.publish("aquavision/telemetry/status",birth,true);
      mqtt.subscribe("aquavision/command/+",0); mqtt.subscribe("aquavision/system/heartbeat",0);
    }
  }
  bool linked=WiFi.status()==WL_CONNECTED && mqtt.connected();
  portENTER_CRITICAL(&sharedMux);
  requestState.link=linked;
  if(!linked){ requestState.open=false;requestState.target=-1;requestState.command=0;requestState.heartbeat=0; }
  portEXIT_CRITICAL(&sharedMux);
  if(linked){
    mqtt.loop();
    if(now-sent>=TELEMETRY_MS){ sent=now;publishReadings(); }
  }
  delay(3);
}

