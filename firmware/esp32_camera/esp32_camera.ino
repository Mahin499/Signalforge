#include <WiFi.h>
#include <PubSubClient.h>
#include <esp_camera.h>
#include <esp_http_server.h>
#include "config.h"

httpd_handle_t server=nullptr;
bool cameraReady=false;
WiFiClient network;
PubSubClient broker(network);
esp_err_t streamCamera(httpd_req_t *req){
  httpd_resp_set_type(req,"multipart/x-mixed-replace;boundary=frame");
  httpd_resp_set_hdr(req,"Cache-Control","no-store");
  while(WiFi.status()==WL_CONNECTED){
    camera_fb_t *frame=esp_camera_fb_get();
    if(!frame) return ESP_FAIL;
    char head[96];
    int n=snprintf(head,sizeof(head),"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n",(unsigned)frame->len);
    esp_err_t err=httpd_resp_send_chunk(req,head,n);
    if(err==ESP_OK) err=httpd_resp_send_chunk(req,(const char*)frame->buf,frame->len);
    esp_camera_fb_return(frame);
    if(err!=ESP_OK || httpd_resp_send_chunk(req,"\r\n",2)!=ESP_OK) return ESP_FAIL;
    vTaskDelay(pdMS_TO_TICKS(70));
  }
  return ESP_FAIL;
}
void setup(){
  Serial.begin(115200);
  camera_config_t c={};
  c.ledc_channel=LEDC_CHANNEL_0;c.ledc_timer=LEDC_TIMER_0;
  c.pin_d0=CAM_D0;c.pin_d1=CAM_D1;c.pin_d2=CAM_D2;c.pin_d3=CAM_D3;c.pin_d4=CAM_D4;c.pin_d5=CAM_D5;c.pin_d6=CAM_D6;c.pin_d7=CAM_D7;
  c.pin_xclk=CAM_XCLK;c.pin_pclk=CAM_PCLK;c.pin_vsync=CAM_VSYNC;c.pin_href=CAM_HREF;
  c.pin_sccb_sda=CAM_SDA;c.pin_sccb_scl=CAM_SCL;c.pin_pwdn=CAM_PWDN;c.pin_reset=CAM_RESET;
  c.xclk_freq_hz=20000000;c.pixel_format=PIXFORMAT_JPEG;c.frame_size=psramFound()?FRAMESIZE_VGA:FRAMESIZE_QVGA;
  c.jpeg_quality=14;c.fb_count=1;c.fb_location=psramFound()?CAMERA_FB_IN_PSRAM:CAMERA_FB_IN_DRAM;
  esp_err_t err=esp_camera_init(&c);
  if(err!=ESP_OK){Serial.printf("Camera init failed: %x\n",err);return;}
  cameraReady=true;
  broker.setServer(MQTT_HOST,MQTT_PORT);
  broker.setKeepAlive(5);
  broker.setSocketTimeout(1);
  WiFi.mode(WIFI_STA);WiFi.setAutoReconnect(true);
  if(strlen(WIFI_SSID))WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
}
void loop(){
  static uint32_t lastAttempt=0;
  if(WiFi.status()==WL_CONNECTED && strlen(MQTT_HOST)){
    if(!broker.connected() && millis()-lastAttempt>3000){
      lastAttempt=millis();
      if(broker.connect("aquavision-camera",MQTT_USER,MQTT_PASS,"aquavision/camera/status",1,true,"{\"online\":false}")){
        char availability[120];
        snprintf(availability,sizeof(availability),"{\"online\":true,\"ts_ms\":%lu,\"port\":81}",(unsigned long)millis());
        broker.publish("aquavision/camera/status",availability,true);
      }
    }
    broker.loop();
  }
  if(cameraReady && WiFi.status()==WL_CONNECTED && !server){
    httpd_config_t cfg=HTTPD_DEFAULT_CONFIG();cfg.server_port=81;cfg.max_open_sockets=2;
    if(httpd_start(&server,&cfg)==ESP_OK){
      httpd_uri_t path={};path.uri="/stream";path.method=HTTP_GET;path.handler=streamCamera;
      httpd_register_uri_handler(server,&path);
      Serial.printf("Camera stream http://%s:81/stream\n",WiFi.localIP().toString().c_str());
    }
  }
  delay(200);
}

