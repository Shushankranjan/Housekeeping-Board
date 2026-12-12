import { useEffect, useRef, useState } from 'react';
import { getRoomDetails, getRooms, type Room, type RoomStatus, type Task } from './api';

const statuses: RoomStatus[] = ['occupied', 'dirty', 'ready'];
const labels: Record<RoomStatus, string> = {
  occupied: 'Occupied', dirty: 'Dirty', ready: 'Ready',
};

type LoadState<T> =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'loaded'; data: T };

function LoadError({ message, retry }: { message: string; retry: () => void }) {
  return <div role="alert" className="notice error">
    <p>{message}</p>
    <button type="button" onClick={retry}>Retry</button>
  </div>;
}

function RoomDetails({ number, close }: { number: number; close: () => void }) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<LoadState<{ room: Room; tasks: Task[] }>>({ status: 'loading' });
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => { heading.current?.focus(); }, []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setState({ status: 'loading' });
    getRoomDetails(number, controller.signal).then(
      (data) => { if (active) setState({ status: 'loaded', data }); },
      () => { if (active) setState({ status: 'error' }); },
    );
    return () => { active = false; controller.abort(); };
  }, [number, attempt]);

  return <section className="details" aria-labelledby="detail-heading">
    <button type="button" className="back" onClick={close}>Back to board</button>
    <h2 id="detail-heading" ref={heading} tabIndex={-1}>Room {number}</h2>
    {state.status === 'loading' && <p role="status">Loading room {number}…</p>}
    {state.status === 'error' && <LoadError
      message={'Could not load room ' + number + ' and its tasks.'}
      retry={() => setAttempt((value) => value + 1)}
    />}
    {state.status === 'loaded' && <>
      <p className={'status-label ' + state.data.room.status}>{labels[state.data.room.status]}</p>
      <h3>Tasks</h3>
      {state.data.tasks.length === 0 ? <p className="muted">No tasks for this room.</p> :
        <ul className="task-list">{state.data.tasks.map((task) => <li key={task.id}>
          <p className="task-description">{task.description}</p>
          <span className="muted">{task.status === 'pending' ? 'Pending' : 'Completed'}</span>
        </li>)}</ul>}
    </>}
  </section>;
}

export default function App() {
  const [attempt, setAttempt] = useState(0);
  const [board, setBoard] = useState<LoadState<Room[]>>({ status: 'loading' });
  const [selected, setSelected] = useState<number | null>(null);
  const roomButtons = useRef(new Map<number, HTMLButtonElement>());

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setBoard({ status: 'loading' });
    getRooms(controller.signal).then(
      (data) => { if (active) setBoard({ status: 'loaded', data }); },
      () => { if (active) setBoard({ status: 'error' }); },
    );
    return () => { active = false; controller.abort(); };
  }, [attempt]);

  function closeDetails() {
    if (selected !== null) roomButtons.current.get(selected)?.focus();
    setSelected(null);
  }

  return <main>
    <header><h1>Housekeeping board</h1></header>
    {selected !== null && <RoomDetails key={selected} number={selected} close={closeDetails} />}
    <section aria-label="Room board">
      {board.status === 'loading' && <p role="status" className="notice">Loading rooms…</p>}
      {board.status === 'error' && <LoadError message="Could not load rooms. Please retry."
        retry={() => setAttempt((value) => value + 1)} />}
      {board.status === 'loaded' && <>
        {board.data.length === 0 && <p className="notice">No rooms found.</p>}
        <div className="groups">{statuses.map((status) => {
          const rooms = board.data.filter((room) => room.status === status)
            .sort((a, b) => a.number - b.number);
          return <section key={status} className="group" aria-labelledby={'group-' + status}>
            <h2 id={'group-' + status}>{labels[status]} <span className="count">{rooms.length}</span></h2>
            {rooms.length === 0 ? <p className="muted">No {status} rooms.</p> :
              <ul className="room-list">{rooms.map((room) => <li key={room.number}>
                <button type="button" className={'room-button ' + status}
                  ref={(button) => {
                    if (button) roomButtons.current.set(room.number, button);
                    else roomButtons.current.delete(room.number);
                  }}
                  aria-label={'Room ' + room.number + ', ' + labels[status]}
                  aria-pressed={selected === room.number}
                  onClick={() => setSelected(room.number)}>
                  <span className="room-number">{room.number}</span>
                  <span>{labels[status]}</span>
                </button>
              </li>)}</ul>}
          </section>;
        })}</div>
      </>}
    </section>
  </main>;
}
