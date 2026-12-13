import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import App from './App';
import type { RoomStatus, Task } from './api';

const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function setup(status: RoomStatus = 'occupied') {
  window.history.replaceState({}, '', '/');
  const tasks: Task[] = [
    { id: 1, room_number: 101, description: 'Bring towels', status: 'pending', kind: 'request', cleaner: null },
    { id: 2, room_number: 101, description: 'Clean room', status: 'pending', kind: 'cleaning', cleaner: null },
    { id: 3, room_number: 101, description: 'Collect tray', status: 'completed', kind: 'request', cleaner: null },
  ];
  const fetchMock = vi.fn<typeof fetch>().mockImplementation(async (input, options) => {
    const path = String(input);
    if (path === '/api/hotel-date') return response({ local_date: '2026-12-13', timezone: 'Asia/Kolkata' });
    if (options?.method === 'POST') {
      tasks[0].status = 'completed';
      return response(tasks[0]);
    }
    if (path.endsWith('/review')) return response([]);
    if (path.endsWith('/notes')) return response({ local_date: '2026-12-13', timezone: 'Asia/Kolkata', notes: [] });
    if (path.endsWith('/cleaners')) return response(['Asha']);
    if (path === '/api/tasks') return response(tasks);
    const room = { number: 101, status };
    return response(path === '/api/rooms' ? [room] : room);
  });
  vi.stubGlobal('fetch', fetchMock);
  return { fetchMock, tasks };
}

async function openRoom(status: string) {
  fireEvent.click(await screen.findByRole('button', { name: 'Room 101, ' + status }));
  const detail = screen.getByRole('region', { name: 'Room 101' });
  await within(detail).findByText('Bring towels');
  return detail;
}

it.each(['occupied', 'dirty'] as const)('completes only the pending guest task in an %s room', async (status) => {
  const { fetchMock } = setup(status);
  render(<App />);
  const detail = await openRoom(status === 'occupied' ? 'Occupied' : 'Dirty');
  expect(within(detail).getAllByRole('checkbox', { name: 'Complete task: Bring towels' })).toHaveLength(1);
  expect(within(within(detail).getByRole('region', { name: 'Pending tasks' })).getByText('Bring towels')).toBeTruthy();
  expect(within(within(detail).getByRole('region', { name: 'Completed tasks' })).getByText('Collect tray')).toBeTruthy();
  const row = within(detail).getByText('Bring towels').closest('li')!;
  fireEvent.click(within(row).getByRole('checkbox', { name: 'Complete task: Bring towels' }));
  const completedSection = within(detail).getByRole('region', { name: 'Completed tasks' });
  const completedTask = await within(completedSection).findByText('Bring towels');
  expect(within(completedTask.closest('li')!).getByText('Completed')).toBeTruthy();
  expect(within(within(detail).getByRole('region', { name: 'Pending tasks' })).queryByText('Bring towels')).toBeNull();
  expect(within(detail).queryByRole('checkbox', { name: 'Complete task: Bring towels' })).toBeNull();
  expect(within(within(detail).getByText('Clean room').closest('li')!).getByText('Pending')).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledWith('/api/rooms/101/tasks/1/complete', { method: 'POST' });
  expect(screen.getByRole('button', { name: 'Room 101, ' + (status === 'occupied' ? 'Occupied' : 'Dirty') })).toBeTruthy();
});

it('hides completion for all tasks in a ready room', async () => {
  setup('ready');
  render(<App />);
  const detail = await openRoom('Ready');
  expect(within(detail).queryByRole('checkbox', { name: 'Complete task: Bring towels' })).toBeNull();
});

it.each([409, 503, 'network'] as const)('keeps pending state after a %s failure and reloads safely', async (failure) => {
  const { fetchMock } = setup();
  const ordinary = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation((input, options) => options?.method === 'POST'
    ? failure === 'network' ? Promise.reject(new Error('private')) : Promise.resolve(response({ detail: 'private' }, failure))
    : ordinary(input, options));
  render(<App />);
  const detail = await openRoom('Occupied');
  fireEvent.click(within(detail).getByRole('checkbox', { name: 'Complete task: Bring towels' }));
  const error = await within(detail).findByRole('alert');
  expect(error.textContent).not.toContain('private');
  expect(within(within(detail).getByText('Bring towels').closest('li')!).getByText('Pending')).toBeTruthy();
  fireEvent.click(within(error).getByRole('button', { name: 'Reload details' }));
  expect((await within(detail).findByRole('checkbox', { name: 'Complete task: Bring towels' }) as HTMLInputElement).disabled).toBe(false);
});

it('disables completion and prevents duplicate writes while saving', async () => {
  const { fetchMock } = setup();
  const ordinary = fetchMock.getMockImplementation()!;
  let finish!: (value: Response) => void;
  fetchMock.mockImplementation((input, options) => options?.method === 'POST'
    ? new Promise<Response>((resolve) => { finish = resolve; }) : ordinary(input, options));
  render(<App />);
  const detail = await openRoom('Occupied');
  const button = within(detail).getByRole('checkbox', { name: 'Complete task: Bring towels' });
  fireEvent.click(button);
  fireEvent.click(button);
  expect((button as HTMLButtonElement).disabled).toBe(true);
  expect(fetchMock.mock.calls.filter(([, options]) => options?.method === 'POST')).toHaveLength(1);
  await act(async () => { finish(response({}, 503)); });
  await within(detail).findByRole('alert');
});
