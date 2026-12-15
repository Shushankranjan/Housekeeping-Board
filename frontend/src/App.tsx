import Icon from './Icon';
import StaffReview from './StaffReview';
import GuestRequest from './GuestRequest';
import RoomNotes from './RoomNotes';
import { useEffect, useRef, useState } from 'react';
import { completeTask, getCleaners, getRoomDetails, getRooms, getHotelDate, saveRoomAction, type Room, type RoomStatus, type Task } from './api';

const statuses: RoomStatus[] = ['occupied', 'dirty', 'ready'];
const labels: Record<RoomStatus, string> = {
  occupied: 'Occupied', dirty: 'Dirty', ready: 'Ready',
};

function useMobileViewport() {
  const [mobile, setMobile] = useState(() => window.innerWidth < 768);
  useEffect(() => {
    const update = () => setMobile(window.innerWidth < 768);
    window.addEventListener('resize', update);
    return () => window.removeEventListener('resize', update);
  }, []);
  return mobile;
}

type LoadState<T> =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'loaded'; data: T };

function LoadError({ message, retry }: { message: string; retry: () => void }) {
  return <div role="alert" className="notice error">
    <p className="with-icon"><Icon name="alert" />{message}</p>
    <button type="button" onClick={retry}>Retry</button>
  </div>;
}

function CleanerPicker({ cleaner, saving, assign }: {
  cleaner: string | null; saving: boolean; assign: (name: string) => void;
}) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<LoadState<string[]>>({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setState({ status: 'loading' });
    getCleaners(controller.signal).then(
      (data) => { if (active) setState({ status: 'loaded', data }); },
      () => { if (active) setState({ status: 'error' }); },
    );
    return () => { active = false; controller.abort(); };
  }, [attempt]);
  return <div className="cleaner-picker">
    {state.status === 'loading' && <p className="loading-text">Loading cleaners…</p>}
    {state.status === 'error' && <LoadError message="Could not load cleaners."
      retry={() => setAttempt((value) => value + 1)} />}
    {state.status === 'loaded' && <label>Cleaner
      <select value={cleaner ?? ''} disabled={saving}
        onChange={(event) => assign(event.target.value)}>
        <option value="" disabled hidden>Choose</option>
        {state.data.map((name) => <option key={name} value={name}>{name}</option>)}
      </select>
    </label>}
  </div>;
}

function RoomDetails({ number, close, changed }: {
  number: number; close: () => void; changed: (room: Room) => void;
}) {
  const mobile = useMobileViewport();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<LoadState<{ room: Room; tasks: Task[] }>>({ status: 'loading' });
  const heading = useRef<HTMLHeadingElement>(null);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const busy = useRef(false);
  const active = useRef(true);

  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);

  async function save(action: 'checkout' | 'clean' | 'cleaner' | 'complete', cleaner?: string, taskId?: number) {
    if (busy.current) return;
    busy.current = true;
    setSaving(true);
    setActionError(null);
    let saved = false;
    try {
      if (action === 'complete') {
        if (taskId === undefined) return;
        await completeTask(number, taskId);
      } else {
        await saveRoomAction(number, action, cleaner);
      }
      saved = true;
      const data = await getRoomDetails(number, new AbortController().signal);
      changed(data.room);
      if (active.current) setState({ status: 'loaded', data });
    } catch (error) {
      if (active.current) setActionError(saved
        ? 'Saved, but could not refresh. Reload details to see the current state.'
        : error instanceof Error && error.message !== 'Failed to fetch'
          ? error.message : 'Could not save. Reload details to confirm the room state before trying again.');
    } finally {
      busy.current = false;
      if (active.current) setSaving(false);
    }
  }

  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, []);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setState({ status: 'loading' });
    getRoomDetails(number, controller.signal).then(
      (data) => {
        if (active) {
          setState({ status: 'loaded', data });
          setActionError(null);
          changed(data.room);
        }
      },
      () => { if (active) setState({ status: 'error' }); },
    );
    return () => { active = false; controller.abort(); };
  }, [number, attempt]);

  return <section className="details room-details" aria-labelledby="detail-heading">
    <button type="button" className="back button-quiet" onClick={close}><Icon name="arrow-left" />{mobile ? 'Back to rooms' : 'Back to board'}</button>
    <h2 className="detail-title" id="detail-heading" ref={heading} tabIndex={-1}>Room {number}</h2>
    {state.status === 'loading' && <p role="status" className="loading-text">Loading room {number}…</p>}
    {state.status === 'error' && <LoadError
      message={'Could not load room ' + number + ' and its tasks.'}
      retry={() => setAttempt((value) => value + 1)}
    />}
    {state.status === 'loaded' && <>
      <p className={'status-label ' + state.data.room.status}><span className="status-dot" aria-hidden="true" />{labels[state.data.room.status]}</p>
      {state.data.room.expected_arrival_date && <p className="arrival-detail"><Icon name="calendar" /><span>Next arrival: {state.data.room.expected_arrival_date}</span></p>}
      <div className="room-actions" aria-busy={saving}>
        {state.data.room.status === 'occupied' && <button type="button" className="button-primary"
          disabled={saving || actionError !== null} onClick={() => void save('checkout')}><Icon name="arrow-right" />Check out guest</button>}
        {state.data.room.status === 'dirty' && <>
          <CleanerPicker saving={saving || actionError !== null}
            cleaner={state.data.tasks.find((task) => task.kind === 'cleaning' && task.status === 'pending')?.cleaner ?? null}
            assign={(name) => void save('cleaner', name)} />
          <div className="clean-action"><button type="button" className="button-primary" disabled={saving || actionError !== null}
            onClick={() => void save('clean')}><Icon name="check" />{mobile ? 'Mark as cleaned' : 'Mark room cleaned'}</button></div>
        </>}
        {saving && <p role="status">Saving…</p>}
        {actionError && <div role="alert" className="notice error">
          <p>{actionError}</p>
          <button type="button" onClick={() => setAttempt((value) => value + 1)}>Reload details</button>
        </div>}
      </div>
      <RoomNotes number={number} />
      <section className="detail-section" aria-label="Room tasks">
      <h3 className="with-icon"><Icon name="check" />Tasks</h3>
      {state.data.tasks.length === 0 && <p className="empty-state">No tasks for this room.</p>}
      {(['pending', 'completed'] as const).map((status) => {
        const tasks = state.data.tasks.filter((task) => task.status === status);
        return <section className="task-group" key={status} aria-labelledby={'tasks-' + status}>
          <h4 id={'tasks-' + status}>{status === 'pending' ? 'Pending tasks' : 'Completed tasks'}</h4>
          {tasks.length === 0 ? <p className="empty-state">No {status} tasks.</p> :
            <ul className="task-list">{tasks.map((task) => <li key={task.id}>
              <div className="task-row">
                <div className="task-content">
                  <p className="task-description">{task.description}</p>
                  <span className={'task-status ' + task.status}>{task.status === 'pending' ? 'Pending' : 'Completed'}</span>
                  {task.kind === 'cleaning' && <p className="muted">Cleaner: {task.cleaner ?? 'Unassigned'}</p>}
                </div>
                {task.kind === 'request' && task.status === 'pending' && state.data.room.status !== 'ready' &&
                  <label className="task-complete">
                    <input type="checkbox" checked={false} disabled={saving || actionError !== null}
                      aria-label={'Complete task: ' + task.description}
                      onChange={() => void save('complete', undefined, task.id)} />
                  </label>}
              </div>
            </li>)}</ul>}
        </section>;
      })}
      </section>
    </>}
  </section>;
}

export default function App() {
  return window.location.pathname === "/guest" ? <GuestRequest />
    : window.location.pathname === "/review" ? <StaffReview page /> : <StaffBoard />;
}

function StaffBoard() {
  const mobile = useMobileViewport();
  const [attempt, setAttempt] = useState(0);
  const [board, setBoard] = useState<LoadState<{ rooms: Room[]; localDate: string }>>({ status: 'loading' });
  const [selected, setSelected] = useState<number | null>(null);
  const roomButtons = useRef(new Map<number, HTMLButtonElement>());
  const selectedRef = useRef<number | null>(null);
  const mobileEntry = useRef(false);

  useEffect(() => {
    function onBack() {
      if (!mobileEntry.current) return;
      mobileEntry.current = false;
      const previous = selectedRef.current;
      selectedRef.current = null;
      setSelected(null);
      if (previous !== null) roomButtons.current.get(previous)?.focus({ preventScroll: true });
    }
    window.addEventListener('popstate', onBack);
    return () => window.removeEventListener('popstate', onBack);
  }, []);

  useEffect(() => {
    if (selected === null || !mobileEntry.current) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = previous; };
  }, [selected]);

  function openRoom(number: number) {
    if (window.innerWidth < 768 && !mobileEntry.current) {
      window.history.pushState({ ...window.history.state, housekeepingRoom: true }, '');
      mobileEntry.current = true;
    }
    selectedRef.current = number;
    setSelected(number);
  }

  function updateRoom(room: Room) {
    setBoard((current) => current.status === 'loaded' ? {
      status: 'loaded', data: { ...current.data,
        rooms: current.data.rooms.map((item) => item.number === room.number ? room : item) },
    } : current);
  }

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setBoard({ status: 'loading' });
    Promise.all([getRooms(controller.signal), getHotelDate(controller.signal)]).then(
      ([rooms, hotelDate]) => { if (active) setBoard({ status: 'loaded',
        data: { rooms, localDate: hotelDate.local_date } }); },
      () => { if (active) setBoard({ status: 'error' }); },
    );
    return () => { active = false; controller.abort(); };
  }, [attempt]);

  function closeDetails() {
    if (mobileEntry.current) { window.history.back(); return; }
    if (selected !== null) roomButtons.current.get(selected)?.focus({ preventScroll: true });
    selectedRef.current = null;
    setSelected(null);
  }

  return <main className="staff-shell">
    <header className="page-header">
      <div className="page-identity"><span className="app-mark"><Icon name="rooms" /></span>
        <div><p className="eyebrow">Hotel operations</p><h1>{mobile ? 'Housekeeping' : 'Housekeeping board'}</h1></div>
      </div>
      <a className="button-link" href="/guest"><Icon name="message" />{mobile ? 'Submit guest request' : 'Guest request'}<Icon name="arrow-right" /></a>
    </header>
    <StaffReview />
    <div className="board-layout">
      <div className={'detail-slot' + (selected === null ? ' is-empty' : '')}>
        {selected !== null ? <RoomDetails key={selected} number={selected} close={closeDetails} changed={updateRoom} />
          : <div className="detail-placeholder"><Icon name="rooms" /><p>Select a room</p><span>View its status, cleaning actions, tasks and notes.</span></div>}
      </div>
    <section className="board" aria-label="Room board">
      {board.status === 'loading' && <p role="status" className="notice">Loading rooms…</p>}
      {board.status === 'error' && <LoadError message="Could not load rooms. Please retry."
        retry={() => setAttempt((value) => value + 1)} />}
      {board.status === 'loaded' && <>
        {board.data.rooms.length === 0 && <p className="notice">No rooms found.</p>}
        <div className="groups">{statuses.map((status) => {
          const rooms = board.data.rooms.filter((room) => room.status === status)
            .sort((a, b) => Number(b.expected_arrival_date === board.data.localDate)
              - Number(a.expected_arrival_date === board.data.localDate) || a.number - b.number);
          return <section key={status} className={'group group-' + status} aria-labelledby={'group-' + status}>
            <h2 id={'group-' + status}><span className="status-dot" aria-hidden="true" />{labels[status]} <span className="count">{rooms.length}</span></h2>
            {rooms.length === 0 ? <p className="empty-state">No {status} rooms.</p> :
              <ul className="room-list">{rooms.map((room) => <li key={room.number}>
                <button type="button" className={'room-button ' + status}
                  ref={(button) => {
                    if (button) roomButtons.current.set(room.number, button);
                    else roomButtons.current.delete(room.number);
                  }}
                  aria-label={'Room ' + room.number + ', ' + labels[status]}
                  aria-pressed={selected === room.number}
                  onClick={() => openRoom(room.number)}>
                  <span className="room-number">{room.number}</span><span className="card-chevron"><Icon name="chevron" /></span>
                  <span className="card-status"><span className="status-dot" aria-hidden="true" />{labels[status]}</span>
                </button>
              </li>)}</ul>}
          </section>;
        })}</div>
      </>}
    </section>
    </div>
  </main>;
}
