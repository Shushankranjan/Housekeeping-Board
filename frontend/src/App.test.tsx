import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import type { Room, Task } from './api';

const rooms = [
  { number: 108, status: 'ready' },
  { number: 103, status: 'occupied' },
  { number: 105, status: 'dirty' },
  { number: 101, status: 'occupied' },
];
const tasks = [
  { id: 1, room_number: 101, description: 'Bring towels', status: 'pending' },
  { id: 2, room_number: 103, description: 'Collect tray', status: 'completed' },
];
const response = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: Error) => void;
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

let fetchMock = vi.fn<typeof fetch>();
beforeEach(() => {
  fetchMock = vi.fn<typeof fetch>();
  // Controlled HTTP responses only in tests. The application always uses Fetch.
  fetchMock.mockImplementation(async (input) => {
    const path = String(input);
    if (path === '/api/rooms') return response(rooms);
    if (path === '/api/tasks') return response(tasks);
    if (path.endsWith('/notes')) return response({ local_date: '2026-12-12', timezone: 'Asia/Kolkata', notes: [] });
    if (path === '/api/cleaners') return response(['Asha', 'Ben', 'Cara']);
    const room = rooms.find((item) => path === '/api/rooms/' + item.number);
    return room ? response(room) : response({ detail: 'Not found' }, 404);
  });
  vi.stubGlobal('fetch', (input: RequestInfo | URL, options?: RequestInit) =>
    input === '/api/hotel-date' ? Promise.resolve(response({ local_date: '2026-12-12', timezone: 'Asia/Kolkata' })) :
    input === '/api/guest-requests/review' ? Promise.resolve(response([])) : fetchMock(input, options));
});

// Controlled responses for UI tests; backend tests exercise real PostgreSQL.
function workflow() {
  const savedRooms: Room[] = [
    { number: 101, status: 'occupied' }, { number: 105, status: 'dirty' },
    { number: 103, status: 'occupied' },
  ];
  const savedTasks: Task[] = [{ id: 1, room_number: 101, description: 'Bring towels',
    status: 'pending', kind: 'request', cleaner: null }];
  fetchMock.mockImplementation(async (input, options) => {
    const path = String(input);
    if (path === '/api/rooms') return response(savedRooms);
    if (path === '/api/tasks') return response(savedTasks);
    if (path.endsWith('/notes')) return response({ local_date: '2026-12-12', timezone: 'Asia/Kolkata', notes: [] });
    if (path === '/api/cleaners') return response(['Asha', 'Ben', 'Cara']);
    const number = Number(path.split('/')[3]);
    const room = savedRooms.find((item) => item.number === number)!;
    if (!options?.method) return response(room);
    let task = savedTasks.find((item) => item.room_number === number && item.kind === 'cleaning');
    if (!task) {
      task = { id: savedTasks.length + 1, room_number: number, description: 'Clean room',
        status: 'pending', kind: 'cleaning', cleaner: null };
      savedTasks.push(task);
    }
    if (path.endsWith('/checkout')) room.status = 'dirty';
    if (path.endsWith('/cleaner')) task.cleaner = JSON.parse(String(options.body)).cleaner;
    if (path.endsWith('/clean')) { task.status = 'completed'; room.status = 'ready'; }
    return response(room);
  });
  return { savedRooms, savedTasks };
}

describe('Phase 3 staff actions', () => {
  it('3.1–3.3: refreshes groups, saves assignment on the cleaning task and preserves requests', async () => {
    const data = workflow();
    render(<App />);
    const detail = await openRoom(101);
    fireEvent.click(await within(detail).findByRole('button', { name: 'Check out guest' }));
    await screen.findByRole('button', { name: 'Room 101, Dirty' });
    const picker = await within(detail).findByRole('combobox', { name: 'Cleaner' });
    fireEvent.change(picker, { target: { value: 'Asha' } });
    await within(detail).findByText('Cleaner: Asha');
    expect(fetchMock.mock.calls.some(([path, options]) => path === '/api/rooms/101/cleaner'
      && options?.method === 'PUT' && options.body === JSON.stringify({ cleaner: 'Asha' }))).toBe(true);
    fireEvent.click(within(detail).getByRole('button', { name: 'Back to board' }));
    const reopened = await openRoom(101);
    await within(reopened).findByText('Cleaner: Asha');
    expect((await within(reopened).findByRole('combobox') as HTMLSelectElement).value).toBe('Asha');
    fireEvent.click(within(reopened).getByRole('button', { name: 'Mark room cleaned' }));
    await screen.findByRole('button', { name: 'Room 101, Ready' });
    await within(reopened).findByText('Completed');
    expect(within(reopened).getByText('Pending')).toBeTruthy();
    expect(within(reopened).queryByRole('combobox')).toBeNull();
    expect(data.savedTasks[0].status).toBe('pending');
    expect(data.savedRooms.find((room) => room.number === 105)?.status).toBe('dirty');
  });

  it('cleans a seeded dirty room without requiring assignment', async () => {
    workflow();
    render(<App />);
    const detail = await openRoom(105);
    fireEvent.click(await within(detail).findByRole('button', { name: 'Mark room cleaned' }));
    await screen.findByRole('button', { name: 'Room 105, Ready' });
    await within(detail).findByText('Cleaner: Unassigned');
  });

  it('disables the action while saving and prevents duplicate submission', async () => {
    workflow();
    const ordinary = fetchMock.getMockImplementation()!;
    const pending = deferred<Response>();
    fetchMock.mockImplementation((input, options) =>
      options?.method ? pending.promise : ordinary(input, options));
    render(<App />);
    const detail = await openRoom(101);
    const button = await within(detail).findByRole('button', { name: 'Check out guest' });
    fireEvent.click(button);
    expect((button as HTMLButtonElement).disabled).toBe(true);
    expect(within(detail).getByRole('status').textContent).toBe('Saving…');
    fireEvent.click(button);
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method)).toHaveLength(1);
    await act(async () => { pending.resolve(response({}, 503)); });
    await within(detail).findByRole('alert');
    expect(within(detail).queryByRole('status')).toBeNull();
  });

  it.each(['http', 'network', 'conflict'])('retains confirmed state after a %s failure and recovers by reloading', async (failure) => {
    workflow();
    const ordinary = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation((input, options) => {
      if (options?.method) return failure === 'network'
        ? Promise.reject(new TypeError('Failed to fetch'))
        : Promise.resolve(response({ detail: 'private internal details' }, failure === 'conflict' ? 409 : 503));
      return ordinary(input, options);
    });
    render(<App />);
    const detail = await openRoom(101);
    fireEvent.click(await within(detail).findByRole('button', { name: 'Check out guest' }));
    const error = await within(detail).findByRole('alert');
    expect(error.textContent).not.toContain('private');
    expect(screen.getByRole('button', { name: 'Room 101, Occupied' })).toBeTruthy();
    expect(within(detail).getByText('Bring towels')).toBeTruthy();
    fireEvent.click(within(error).getByRole('button', { name: 'Reload details' }));
    await within(detail).findByRole('button', { name: 'Check out guest' });
    expect(within(detail).queryByRole('alert')).toBeNull();
  });

  it('retries only reads if a successful save cannot be refreshed', async () => {
    workflow();
    const ordinary = fetchMock.getMockImplementation()!;
    let failRefresh = false;
    fetchMock.mockImplementation(async (input, options) => {
      if (options?.method) { const result = await ordinary(input, options); failRefresh = true; return result; }
      if (input === '/api/tasks' && failRefresh) return response({}, 503);
      return ordinary(input, options);
    });
    render(<App />);
    const detail = await openRoom(101);
    fireEvent.click(await within(detail).findByRole('button', { name: 'Check out guest' }));
    await within(detail).findByText('Saved, but could not refresh. Reload details to see the current state.');
    failRefresh = false;
    fireEvent.click(within(detail).getByRole('button', { name: 'Reload details' }));
    await screen.findByRole('button', { name: 'Room 101, Dirty' });
    await within(detail).findByRole('button', { name: 'Mark room cleaned' });
    expect(fetchMock.mock.calls.filter(([, options]) => options?.method)).toHaveLength(1);
  });

  it('restores the confirmed cleaner selection after a failed assignment', async () => {
    const data = workflow();
    data.savedTasks.push({ id: 2, room_number: 105, description: 'Clean room',
      status: 'pending', kind: 'cleaning', cleaner: 'Ben' });
    const ordinary = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation((input, options) => options?.method
      ? Promise.resolve(response({}, 503)) : ordinary(input, options));
    render(<App />);
    const detail = await openRoom(105);
    const picker = await within(detail).findByRole('combobox', { name: 'Cleaner' });
    fireEvent.change(picker, { target: { value: 'Cara' } });
    await within(detail).findByRole('alert');
    expect((picker as HTMLSelectElement).value).toBe('Ben');
    expect(within(detail).getByText('Cleaner: Ben')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Room 105, Dirty' })).toBeTruthy();
  });

  it('does not replace the next room details when an earlier save finishes', async () => {
    workflow();
    const ordinary = fetchMock.getMockImplementation()!;
    const pending = deferred<Response>();
    fetchMock.mockImplementation((input, options) =>
      options?.method ? pending.promise : ordinary(input, options));
    render(<App />);
    const detail = await openRoom(101);
    fireEvent.click(await within(detail).findByRole('button', { name: 'Check out guest' }));
    const next = await openRoom(103);
    await within(next).findByRole('button', { name: 'Check out guest' });
    await act(async () => {
      await ordinary('/api/rooms/101/checkout', { method: 'POST' });
      pending.resolve(response({}));
    });
    await screen.findByRole('button', { name: 'Room 101, Dirty' });
    expect(within(next).getByText('Occupied')).toBeTruthy();
    expect(within(next).queryByText('Clean room')).toBeNull();
  });

  it('keeps cleaning available when the cleaner list fails, and retries that list', async () => {
    workflow();
    const ordinary = fetchMock.getMockImplementation()!;
    let failed = true;
    fetchMock.mockImplementation((input, options) => input === '/api/cleaners' && failed
      ? Promise.resolve(response({}, 503)) : ordinary(input, options));
    render(<App />);
    const detail = await openRoom(105);
    const error = await within(detail).findByRole('alert');
    expect((within(detail).getByRole('button', { name: 'Mark room cleaned' }) as HTMLButtonElement).disabled).toBe(false);
    failed = false;
    fireEvent.click(within(error).getByRole('button', { name: 'Retry' }));
    await within(detail).findByRole('combobox', { name: 'Cleaner' });
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

async function openRoom(number: number) {
  fireEvent.click(await screen.findByRole('button', { name: new RegExp('^Room ' + number + ',') }));
  return screen.getByRole('region', { name: 'Room ' + number });
}

describe('Phase 2 read-only board', () => {
  it('2.1: groups every room once in stable status and room-number order', async () => {
    render(<App />);
    await screen.findByRole('button', { name: 'Room 101, Occupied' });
    const groups = ['Occupied', 'Dirty', 'Ready'].map((name) =>
      screen.getByRole('region', { name: new RegExp('^' + name) }));
    expect(screen.getAllByRole('heading', { level: 2 }).map((item) => item.textContent))
      .toEqual(['Occupied 2', 'Dirty 1', 'Ready 1']);
    expect(within(groups[0]).getAllByRole('button').map((item) => item.getAttribute('aria-label')))
      .toEqual(['Room 101, Occupied', 'Room 103, Occupied']);
    expect(within(groups[1]).getByRole('button').textContent).toContain('105');
    expect(within(groups[2]).getByRole('button').textContent).toContain('108');
    expect(screen.getAllByRole('button')).toHaveLength(rooms.length);
    expect(fetchMock.mock.calls.every(([, options]) => !options?.method || options.method === 'GET')).toBe(true);
  });

  it('2.2: shows live room details and only matching tasks, with a return path', async () => {
    render(<App />);
    const first = await openRoom(101);
    await within(first).findByText('Bring towels');
    expect(within(first).getByText('Pending')).toBeTruthy();
    expect(within(first).getByText('Occupied')).toBeTruthy();
    expect(within(first).queryByText('Collect tray')).toBeNull();
    fireEvent.click(within(first).getByRole('button', { name: 'Back to board' }));
    expect(screen.queryByRole('region', { name: 'Room 101' })).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Room 101, Occupied' }));
    const second = await openRoom(103);
    await within(second).findByText('Collect tray');
    expect(within(second).getByText('Completed')).toBeTruthy();
    expect(within(second).queryByText('Bring towels')).toBeNull();
    expect(fetchMock.mock.calls.some(([path]) => path === '/api/rooms/103')).toBe(true);
  });

  it('2.3: distinguishes loading from empty data until the board responds', async () => {
    const pending = deferred<Response>();
    fetchMock.mockReturnValueOnce(pending.promise);
    render(<App />);
    expect(screen.getByRole('status').textContent).toBe('Loading rooms…');
    expect(screen.queryByText('No rooms found.')).toBeNull();
    await act(async () => { pending.resolve(response(rooms)); });
    await screen.findByRole('button', { name: 'Room 101, Occupied' });
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('2.4: names empty status groups and empty task lists', async () => {
    fetchMock.mockResolvedValueOnce(response(rooms.filter((room) => room.status !== 'dirty')));
    render(<App />);
    await screen.findByText('No dirty rooms.');
    const detail = await openRoom(108);
    await within(detail).findByText('No tasks for this room.');
    expect(within(detail).getByText('Ready')).toBeTruthy();
  });

  it('distinguishes an entirely empty board from a failed request', async () => {
    fetchMock.mockResolvedValueOnce(response([]));
    render(<App />);
    await screen.findByText('No rooms found.');
    for (const status of ['occupied', 'dirty', 'ready']) {
      expect(screen.getByText('No ' + status + ' rooms.')).toBeTruthy();
    }
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it.each(['http', 'network'])('2.5, 2.extra2: recovers from a %s error on retry', async (failure) => {
    if (failure === 'http') fetchMock.mockResolvedValueOnce(response({ detail: 'Unavailable' }, 503));
    else fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    render(<App />);
    const error = await screen.findByRole('alert');
    expect(screen.queryByText('No rooms found.')).toBeNull();
    fireEvent.click(within(error).getByRole('button', { name: 'Retry' }));
    await screen.findByRole('button', { name: 'Room 101, Occupied' });
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getAllByRole('button')).toHaveLength(rooms.length);
  });

  it.each(['resolve', 'reject'])('2.extra1: ignores a late %s after selecting another room', async (outcome) => {
    const pending = deferred<Response>();
    const ordinaryFetch = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation((input, options) =>
      input === '/api/rooms/101' ? pending.promise : ordinaryFetch(input, options));
    render(<App />);
    const first = await openRoom(101);
    expect(within(first).getByRole('status').textContent).toContain('Loading room 101');
    expect(within(first).queryByText('Bring towels')).toBeNull();
    const second = await openRoom(103);
    await within(second).findByText('Collect tray');
    await act(async () => {
      if (outcome === 'resolve') pending.resolve(response(rooms.find((room) => room.number === 101)));
      else pending.reject(new Error('Late failure'));
    });
    expect(screen.queryByRole('region', { name: 'Room 101' })).toBeNull();
    expect(within(second).getByText('Collect tray')).toBeTruthy();
    expect(within(second).queryByText('Bring towels')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
    const oldCall = fetchMock.mock.calls.find(([path]) => path === '/api/rooms/101');
    expect(oldCall?.[1]?.signal?.aborted).toBe(true);
  });

  it('clears prior room content while the next room loads', async () => {
    const pending = deferred<Response>();
    const ordinaryFetch = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation((input, options) =>
      input === '/api/rooms/103' ? pending.promise : ordinaryFetch(input, options));
    render(<App />);
    await within(await openRoom(101)).findByText('Bring towels');
    const next = await openRoom(103);
    expect(within(next).getByRole('status').textContent).toContain('Loading room 103');
    expect(screen.queryByText('Bring towels')).toBeNull();
    await act(async () => { pending.resolve(response({ number: 103, status: 'dirty' })); });
    await within(next).findByText('Collect tray');
    // Detail status comes from the detail API, not the cached board entry.
    expect(within(next).getByText('Dirty')).toBeTruthy();
  });

  it('shows a task load failure as an error and retries both detail requests', async () => {
    const ordinaryFetch = fetchMock.getMockImplementation()!;
    let failTasks = true;
    fetchMock.mockImplementation((input, options) => {
      if (input === '/api/tasks' && failTasks) return Promise.resolve(response({}, 503));
      return ordinaryFetch(input, options);
    });
    render(<App />);
    const detail = await openRoom(101);
    const error = await within(detail).findByRole('alert');
    expect(within(detail).queryByText('No tasks for this room.')).toBeNull();
    failTasks = false;
    fireEvent.click(within(error).getByRole('button', { name: 'Retry' }));
    await within(detail).findByText('Bring towels');
    expect(within(detail).queryByRole('alert')).toBeNull();
    expect(fetchMock.mock.calls.filter(([path]) => path === '/api/rooms/101')).toHaveLength(2);
  });
});
