import { useCallback, useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { ExternalLink, RefreshCw } from "lucide-react";
import { api } from "./model";

type Link = { url: string; expires: number };
export function PhoneLink({
  deviceId,
  name,
}: {
  deviceId: number;
  name: string;
}) {
  const [link, setLink] = useState<Link | null>(null);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const issue = useCallback(
    () => api<Link>(`devices/${deviceId}/invite`, { method: "POST" }),
    [deviceId],
  );
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    setLink(null);
    setError("");
    issue()
      .then((result) => {
        if (!live) return;
        setLink(result);
        timer = setTimeout(
          () => setVersion((v) => v + 1),
          Math.max(1000, result.expires * 1000 - Date.now()),
        );
      })
      .catch(() => {
        if (live)
          setError(
            "Phone link unavailable. Check the station network connection.",
          );
      });
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [issue, version]);
  return (
    <section className="device-card" aria-label="User app pairing">
      <b>Open the user app</b>
      <p className="hint">
        Scan once on the same Wi-Fi to link a phone to {name}.
      </p>
      {link && (
        <div className="phone-link">
          <QRCodeSVG
            value={link.url}
            size={148}
            marginSize={4}
            level="M"
            title={"Pair with " + name}
          />
          <div>
            <p className="tiny-code">{link.url.split("#")[0]}</p>
            <a
              className="btn"
              href={link.url}
              target="_blank"
              rel="noreferrer"
              onClick={() => setVersion((v) => v + 1)}
            >
              <ExternalLink size={14} />
              Open User App
            </a>
          </div>
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      <button className="btn" onClick={() => setVersion((v) => v + 1)}>
        <RefreshCw size={13} />
        New pairing code
      </button>
    </section>
  );
}
