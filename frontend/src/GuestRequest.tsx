import Icon from './Icon';
import { useRef, useState, type FormEvent } from 'react';
import { submitGuestRequest } from './api';

export default function GuestRequest() {
  const [room, setRoom] = useState('');
  const [message, setMessage] = useState('');
  const [saving, setSaving] = useState(false);
  const [receipt, setReceipt] = useState<{ room_number: number; message: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const busy = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current) return;
    setError(null);
    if (!/^\d+$/.test(room) || !Number.isSafeInteger(Number(room)) || !message.trim()) {
      setError('Enter a room number and a nonblank request.');
      return;
    }
    busy.current = true;
    setSaving(true);
    try {
      const result = await submitGuestRequest(Number(room), message);
      setReceipt({ room_number: result.room_number, message: result.message });
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Could not send your request.');
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  return <main className="guest-shell">
    <header className="guest-header"><span className="app-mark"><Icon name="message" /></span>
      <h1>Guest request</h1><p>Let us know what you need for your room.</p>
    </header>
    {receipt ? <section className="guest-confirmation" aria-label="Request confirmation">
      <span className="confirmation-mark"><Icon name="check" /></span>
      <h2>Request received</h2>
      <p role="status" className="receipt">Room {receipt.room_number}: <span className="receipt-message">{receipt.message}</span></p>
    </section> :
      <form className="guest-form" onSubmit={(event) => void submit(event)} aria-busy={saving}>
        <label>Room number<input inputMode="numeric" aria-describedby="selected-room" required value={room} disabled={saving}
          onChange={(event) => setRoom(event.target.value)} /></label>
        <p id="selected-room" className="selected-room"><Icon name="rooms" />Selected room: {room || 'None'}</p>
        <label>Your request<textarea aria-describedby="request-hint" required rows={5} value={message} disabled={saving}
          onChange={(event) => setMessage(event.target.value)} /></label>
        <p id="request-hint" className="field-hint">Describe your request, including any timing or quantity you need.</p>
        <button type="submit" className="button-primary" disabled={saving}><Icon name={saving ? 'clock' : 'arrow-right'} />{saving ? 'Sending…' : 'Send request'}</button>
        {error && <p role="alert" className="notice error with-icon"><Icon name="alert" />{error}</p>}
      </form>}
  </main>;
}
