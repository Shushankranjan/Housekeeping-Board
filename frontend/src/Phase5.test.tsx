import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import App from './App';

const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
const originals = [
  { id: 1, room_number: 103, message: '  Can you bring the usual?\nFull original  ', status: 'review' },
  { id: 2, room_number: 101, message: '<script>alert(1)</script>\nBring towels and the usual', status: 'processing' },
];
let fetchMock = vi.fn<typeof fetch>();
beforeEach(() => {
  window.history.replaceState({}, '', '/');
  fetchMock = vi.fn<typeof fetch>();
  fetchMock.mockImplementation(async (input) => {
    if (input === '/api/hotel-date') return response({ local_date: '2026-12-13', timezone: 'Asia/Kolkata' });
    if (input === '/api/guest-requests/review') return response(originals);
    if (input === '/api/rooms') return response([{ number: 103, status: 'occupied' }]);
    if (input === '/api/tasks') return response([]);
    if (String(input).endsWith('/notes')) return response({ local_date: '2026-12-12', timezone: 'Asia/Kolkata', notes: [] });
    return response({ number: 103, status: 'occupied' });
  });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('opens the board indicator to full original text and rooms, separately from tasks and notes', async () => {
  const view = render(<App />);
  const link = await screen.findByRole('link', { name: 'Guest requests for review (2)' });
  expect(link.getAttribute('href')).toBe('/review');
  expect(screen.queryByText(originals[0].message)).toBeNull();
  view.unmount();
  window.history.pushState({}, '', '/review');
  const page = render(<App />);
  await screen.findByText('Needs review');
  expect(screen.getByRole('link', { name: 'Back to board' }).getAttribute('href')).toBe('/');
  const review = screen.getByRole('region', { name: 'Guest requests for review' });
  expect(within(review).getByRole('heading', { name: 'Room 103' })).toBeTruthy();
  expect(within(review).getByRole('heading', { name: 'Room 101' })).toBeTruthy();
  expect(review.querySelector('.task-description')?.textContent).toBe(originals[0].message);
  expect(review.querySelectorAll('.task-description')[1].textContent).toBe(originals[1].message);
  expect(review.querySelector('script')).toBeNull();
  expect(within(review).getByText('Needs review')).toBeTruthy();
  expect(within(review).getByText('Processing not confirmed')).toBeTruthy();
  expect(review.querySelector('button')).toBeNull();
  page.unmount();
  window.history.replaceState({}, '', '/');
  render(<App />);
  fireEvent.click(await screen.findByRole('button', { name: 'Room 103, Occupied' }));
  const room = screen.getByRole('region', { name: 'Room 103' });
  await within(room).findByText('No tasks for this room.');
  await within(room).findByText('No active notes for this room.');
  expect(room.textContent).not.toContain('the usual');
  expect(fetchMock.mock.calls.filter(([path]) => path === '/api/guest-requests/review')).toHaveLength(3);
  expect(fetchMock.mock.calls.every(([, options]) => !options?.method)).toBe(true);
});

it('distinguishes pending review loading from an empty result', async () => {
  const ordinary = fetchMock.getMockImplementation()!;
  let finish!: (value: Response) => void;
  const pending = new Promise<Response>((resolve) => { finish = resolve; });
  fetchMock.mockImplementation((input, options) => input === '/api/guest-requests/review' ? pending : ordinary(input, options));
  render(<App />);
  expect(screen.getByText('Loading requests for review…')).toBeTruthy();
  await screen.findByRole('button', { name: 'Room 103, Occupied' });
  expect(screen.queryByText('No guest requests for review.')).toBeNull();
  await act(async () => { finish(response([])); });
  await screen.findByText('No guest requests for review.');
  expect(screen.queryByText('Loading requests for review…')).toBeNull();
});

it.each(['http', 'network'])('shows a safe %s review error while rooms remain usable, then retries', async (failure) => {
  const ordinary = fetchMock.getMockImplementation()!;
  let failed = true;
  fetchMock.mockImplementation((input, options) => {
    if (input === '/api/guest-requests/review' && failed) return failure === 'network'
      ? Promise.reject(new Error('private provider detail')) : Promise.resolve(response({ detail: 'private provider detail' }, 503));
    return ordinary(input, options);
  });
  render(<App />);
  const review = screen.getByRole('region', { name: 'Guest requests for review' });
  const error = await within(review).findByRole('alert');
  expect(error.textContent).not.toContain('private');
  expect(within(review).queryByText('No guest requests for review.')).toBeNull();
  fireEvent.click(await screen.findByRole('button', { name: 'Room 103, Occupied' }));
  await within(screen.getByRole('region', { name: 'Room 103' })).findByRole('button', { name: 'Check out guest' });
  failed = false;
  fireEvent.click(within(error).getByRole('button', { name: 'Retry review requests' }));
  await within(review).findByText('Guest requests for review (2)');
  expect(within(review).queryByRole('alert')).toBeNull();
});

it('does not fetch staff review messages on the guest entry page', async () => {
  window.history.replaceState({}, '', '/guest');
  render(<App />);
  expect(screen.getByRole('heading', { name: 'Guest request' })).toBeTruthy();
  expect(fetchMock).not.toHaveBeenCalled();
});

it('shows an empty state and retries errors on the review page', async () => {
  window.history.replaceState({}, '', '/review');
  let failed = true;
  fetchMock.mockImplementation(async () => failed ? response({}, 503) : response([]));
  render(<App />);
  const error = await screen.findByRole('alert');
  failed = false;
  fireEvent.click(within(error).getByRole('button', { name: 'Retry review requests' }));
  await screen.findByText('No guest requests for review.');
  expect(screen.queryByRole('alert')).toBeNull();
});
