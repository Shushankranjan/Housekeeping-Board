import { useRef, useState, type FormEvent } from 'react';
import { submitGuestRequest } from './api';

export default function GuestRequest() {
  const [room, setRoom] = useState('');
  const [message, setMessage] = useState('');
  const [saving, setSaving] = useState(false);
  const [receipt, setReceipt] = useState<string | null>(null);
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
      setReceipt('Room ' + result.room_number + ': ' + result.message);
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Could not send your request.');
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  return <main>
    <h1>Guest request</h1>
    {receipt ? <p role="status" className="notice">{receipt}</p> :
      <form className="guest-form details" onSubmit={(event) => void submit(event)} aria-busy={saving}>
        <label>Room number<input inputMode="numeric" required value={room} disabled={saving}
          onChange={(event) => setRoom(event.target.value)} /></label>
        <p>Selected room: {room || 'None'}</p>
        <label>Your request<textarea required rows={5} value={message} disabled={saving}
          onChange={(event) => setMessage(event.target.value)} /></label>
        <button type="submit" disabled={saving}>{saving ? 'Sending…' : 'Send request'}</button>
        {error && <p role="alert" className="notice error">{error}</p>}
      </form>}
  </main>;
}
