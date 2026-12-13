import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import App from './App';
import type { Room, RoomStatus, Task } from './api';

const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function setup(status: RoomStatus = 'dirty') {
  window.history.replaceState({}, '', '/');
  const rooms: Room[] = [
    { number: 104, status, expected_arrival_date: null },
    { number: 108, status, expected_arrival_date: '2026-12-13' },
    { number: 101, status, expected_arrival_date: '2026-12-14' },
  ];
  const tasks: Task[] = [
    { id: 1, room_number: 108, description: 'Clean room', status: 'pending', kind: 'cleaning', cleaner: 'Ben' },
    { id: 2, room_number: 104, description: 'Bring towels', status: 'pending', kind: 'request', cleaner: null },
  ];
  const state = { localDate: '2026-12-13', dateFailed: false };
  const fetchMock = vi.fn<typeof fetch>().mockImplementation(async (input) => {
    const path = String(input);
    if (path === '/api/hotel-date') return state.dateFailed ? response({}, 503)
      : response({ local_date: state.localDate, timezone: 'Asia/Kolkata' });
    if (path === '/api/rooms') return response(rooms);
    if (path === '/api/tasks') return response(tasks);
    if (path === '/api/cleaners') return response(['Asha', 'Ben', 'Cara']);
    if (path.endsWith('/review')) return response([]);
    if (path.endsWith('/notes')) return response({ local_date: state.localDate, timezone: 'Asia/Kolkata', notes: [] });
    const room = rooms.find((item) => path === '/api/rooms/' + item.number);
    if (room) return response(room);
    throw new Error('Unexpected request: ' + path);
  });
  vi.stubGlobal('fetch', fetchMock);
  return { state, rooms, tasks, fetchMock };
}

function order(label: string) {
  return within(screen.getByRole('region', { name: new RegExp('^' + label) }))
    .getAllByRole('button').map((item) => item.getAttribute('aria-label'));
}

it('B.1/B.extra1: reloads with the next hotel date and preserves statuses, tasks and cleaner', async () => {
  const data = setup();
  const original = JSON.stringify({ rooms: data.rooms, tasks: data.tasks });
  const view = render(<App />);
  await screen.findByRole('button', { name: 'Room 108, Dirty' });
  expect(order('Dirty')).toEqual(['Room 108, Dirty', 'Room 101, Dirty', 'Room 104, Dirty']);
  fireEvent.click(screen.getByRole('button', { name: 'Room 108, Dirty' }));
  await within(screen.getByRole('region', { name: 'Room 108' })).findByText('Cleaner: Ben');
  view.unmount();
  data.state.localDate = '2026-12-14';
  render(<App />);
  await screen.findByRole('button', { name: 'Room 101, Dirty' });
  expect(order('Dirty')).toEqual(['Room 101, Dirty', 'Room 104, Dirty', 'Room 108, Dirty']);
  fireEvent.click(screen.getByRole('button', { name: 'Room 108, Dirty' }));
  await within(screen.getByRole('region', { name: 'Room 108' })).findByText('Cleaner: Ben');
  fireEvent.click(screen.getByRole('button', { name: 'Room 104, Dirty' }));
  await within(screen.getByRole('region', { name: 'Room 104' })).findByText('Bring towels');
  expect(JSON.stringify({ rooms: data.rooms, tasks: data.tasks })).toBe(original);
  expect(data.fetchMock.mock.calls.filter(([path]) => path === '/api/hotel-date')).toHaveLength(2);
  expect(data.fetchMock.mock.calls.every(([, options]) => !options?.method)).toBe(true);
});

it.each(['occupied', 'dirty', 'ready'] as const)('sorts same-day ties and ordinary rooms by number in %s', async (status) => {
  const data = setup(status);
  data.rooms.push({ number: 102, status, expected_arrival_date: '2026-12-13' });
  data.rooms.push({ number: 103, status, expected_arrival_date: '2026-12-12' });
  data.rooms.push({ number: 106, status }); // Missing dates also have ordinary priority.
  render(<App />);
  const label = status[0].toUpperCase() + status.slice(1);
  await screen.findByRole('button', { name: 'Room 108, ' + label });
  expect(order(label)).toEqual([102, 108, 101, 103, 104, 106].map((number) => 'Room ' + number + ', ' + label));
});

it('keeps status groups separate while prioritizing arrivals in each', async () => {
  const data = setup();
  data.rooms.push(
    { number: 109, status: 'occupied', expected_arrival_date: '2026-12-13' },
    { number: 102, status: 'occupied', expected_arrival_date: null },
    { number: 110, status: 'ready', expected_arrival_date: '2026-12-13' },
    { number: 103, status: 'ready', expected_arrival_date: null },
  );
  render(<App />);
  await screen.findByRole('button', { name: 'Room 108, Dirty' });
  expect(order('Occupied')).toEqual(['Room 109, Occupied', 'Room 102, Occupied']);
  expect(order('Ready')).toEqual(['Room 110, Ready', 'Room 103, Ready']);
  expect(order('Dirty')).toEqual(['Room 108, Dirty', 'Room 101, Dirty', 'Room 104, Dirty']);
});

it('shows a retryable load error if the hotel date is unavailable', async () => {
  const data = setup();
  data.state.dateFailed = true;
  render(<App />);
  const error = await screen.findByRole('alert');
  expect(screen.queryByRole('button', { name: 'Room 108, Dirty' })).toBeNull();
  data.state.dateFailed = false;
  fireEvent.click(within(error).getByRole('button', { name: 'Retry' }));
  await screen.findByRole('button', { name: 'Room 108, Dirty' });
  expect(order('Dirty')[0]).toBe('Room 108, Dirty');
});
