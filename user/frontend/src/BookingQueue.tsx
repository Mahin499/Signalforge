import { useMemo } from "react";
import QRCode from "qrcode";
import { Check, CircleUserRound, Clock3, ListOrdered, QrCode, ScanLine, Ticket, UserRound, UsersRound, Waves } from "lucide-react";
import { isActive, myBooking, queueNumber, serving, type Booking, type Session } from "./simulation";
import { duration, Metric } from "./ui";

function PassCode({ value }: { value: string }) {
  const { size, path } = useMemo(() => {
    const { modules } = QRCode.create(value, { errorCorrectionLevel: "M" });
    let path = "";
    for (let y = 0; y < modules.size; y++) {
      for (let x = 0; x < modules.size; x++) {
        if (modules.get(y, x)) path += `M${x + 4} ${y + 4}h1v1h-1z`;
      }
    }
    return { size: modules.size + 8, path };
  }, [value]);
  return <svg className="pass-code" role="img" aria-label="Scannable QR booking pass" viewBox={`0 0 ${size} ${size}`} shapeRendering="crispEdges">
    <rect width={size} height={size} fill="white"/><path d={path} fill="#142443"/>
  </svg>;
}

function QueueRow({ b, flowing }: { b: Booking; flowing: boolean }) {
  const timed = b.status === "Checking in" || b.status === "Collecting";
  return <li className={`queue-row ${b.mine ? "mine" : ""}`}>
    <div className="queue-person"><span className={`person-icon ${b.mine ? "is-mine" : ""}`}>{b.mine ? <CircleUserRound size={18}/> : <UserRound size={17}/>}</span>
      <div><strong>{queueNumber(b.number)}</strong><small>{b.mine ? "You" : "Simulated resident"}</small></div></div>
    <div className="queue-state"><span className={`status-tag status-${b.status.toLowerCase().replace(" ", "-")}`}>{b.status}</span>
      {timed && <small>{flowing ? duration(b.remaining) + " left" : "Supply paused"}</small>}</div>
  </li>;
}

type Props = { session: Session | null; act: (action: "book" | "cancel" | "verify") => void };
export function BookingQueue({ session, act }: Props) {
  const active = session?.bookings.filter(isActive) ?? [];
  const history = session?.bookings.filter(b => !isActive(b)).reverse() ?? [];
  const mine = session && myBooking(session);
  const current = session && serving(session);
  const ahead = mine ? active.filter(b => b.number < mine.number) : [];
  const pause = session && !session.flowing ? Math.ceil((session.changesAt - session.now) / 1000) : 0;
  const wait = ahead.reduce((total, b) => total + (b.status === "Collecting" ? b.remaining : b.status === "Checking in" ? b.remaining + 5 : 12), pause);
  const lastMine = history.find(b => b.mine);
  return <div className="view-layout">
    <div className="queue-stats stats-grid">
      <Metric icon={Waves} tone="blue" label="Currently serving" value={current ? queueNumber(current.number) : undefined}/>
      <Metric icon={UsersRound} tone="teal" label="Total waiting" value={session ? active.filter(b => b.status === "Waiting").length : undefined}/>
      <Metric icon={Ticket} tone="violet" label="My queue number" value={mine ? queueNumber(mine.number) : undefined}/>
      <Metric icon={ListOrdered} tone="amber" label="People ahead of me" value={mine ? ahead.length : undefined}/>
    </div>
    <div className="booking-grid">
      <section className="surface my-pass">
        <div className="pass-heading"><span className="hero-kicker"><Ticket size={16}/>Collection pass</span><h2>My QR booking pass</h2></div>
        <div className="pass-body">
          {mine && session ? <>
            <div className="pass-identity"><span className="pass-number">{queueNumber(mine.number)}</span><span className={'status-tag status-' + mine.status.toLowerCase().replace(" ", "-")}>{mine.status}</span></div>
            <PassCode value={`AquaQueue:SIM:${session.id}:${queueNumber(mine.number)}`}/>
            <p className="pass-help">{mine.status === "Checking in" ? (session.flowing ? `Check in within ${mine.remaining} seconds.` : "Check-in resumes when water returns.")
              : mine.status === "Collecting" ? "Simulated QR verified. Collection in progress." : "Your pass is ready for your turn at the tap."}</p>
          </> : <div className="pass-empty empty-copy"><span className="qr-frame"><QrCode size={43} strokeWidth={1.25}/></span>
            <strong>{lastMine?.status === "Collected" ? "Collection complete" : lastMine?.status === "No Show" ? "Check-in missed" : lastMine?.status === "Cancelled" ? "Booking cancelled" : "No active booking"}</strong>
            <p>{session?.flowing ? "Book a turn to generate your QR pass." : "Booking opens when water is available."}</p></div>}
          <div className="pass-divider"/>
          <div className="wait-estimate"><span><Clock3 size={16}/> Estimated wait</span><strong>{mine ? (mine.status !== "Waiting" && session?.flowing ? "Your turn" : "~" + duration(wait)) : "—"}</strong></div>
          {mine ? <>
            {mine.status === "Checking in" && <button className="action-primary" disabled={!session?.flowing} onClick={() => act("verify")}><ScanLine size={17}/>Simulate QR verification</button>}
            {mine.status === "Collecting" ? <div className="verified"><Check size={16}/>Pass verified</div>
              : <button className="cancel-button" onClick={() => act("cancel")}>Cancel Booking</button>}
          </> : <button className="action-primary" disabled={!session?.flowing} onClick={() => act("book")}><Ticket size={17}/>Book My Turn</button>}
        </div>
      </section>
      <section className="surface live-queue">
        <div className="panel-heading"><div className="panel-title"><span className="heading-icon"><ListOrdered size={20}/></span><h2>Live queue</h2></div>
          <span className={'live-state ' + (session ? "active" : "")}><i className="dot"/>{session ? "Simulated" : "Offline"}</span></div>
        {active.length ? <ol className="queue-list">{active.map(b => <QueueRow key={b.number} b={b} flowing={!!session?.flowing}/>)}</ol>
          : <div className="queue-empty empty-copy"><span className="empty-symbol"><UsersRound size={26}/></span><strong>The queue is empty</strong>
            <p>{session ? "New bookings will appear here." : "Enable simulation to start the queue."}</p></div>}
        {history.length > 0 && <details className="queue-history"><summary>Recent activity <span>{history.length}</span></summary>
          <ol>{history.map(b => <QueueRow key={b.number} b={b} flowing={false}/>)}</ol></details>}
      </section>
    </div>
  </div>;
}
