import Icon from './Icon';
import { useEffect, useState } from 'react';
import { getRoomNotes, type RoomNotes as Notes } from './api';

export default function RoomNotes({ number }: { number: number }) {
  const [attempt, setAttempt] = useState(0);
  const [data, setData] = useState<Notes | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setData(null);
    setError(false);
    getRoomNotes(number, controller.signal).then(
      (value) => { if (active) setData(value); },
      () => { if (active) setError(true); },
    );
    return () => { active = false; controller.abort(); };
  }, [number, attempt]);
  return <section className="detail-section room-notes" aria-label="Room notes">
    <h3 className="with-icon"><Icon name="note" />Notes</h3>
    {error ? <div role="alert" className="notice error"><p>Could not load notes.</p>
      <button type="button" onClick={() => setAttempt((value) => value + 1)}>Retry notes</button></div>
      : data ? <>
        <p className="note-date">Hotel date: {data.local_date} ({data.timezone})</p>
        {data.notes.length === 0 ? <p className="empty-state">No active notes for this room.</p> :
          <ul className="task-list note-list">{data.notes.map((note) => <li key={note.id}>
            <p className="task-description">{note.description}</p>
            {note.applies_on && <p className="muted">Applies on {note.applies_on}</p>}
          </li>)}</ul>}
      </> : <p className="loading-text">Loading notes…</p>}
  </section>;
}
