import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import App from './App';

const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
let fetchMock = vi.fn<typeof fetch>();
beforeEach(() => {
  window.history.replaceState({}, '', '/guest');
  fetchMock = vi.fn<typeof fetch>();
  vi.stubGlobal('fetch', (input: RequestInfo | URL, options?: RequestInit) =>
    input === '/api/guest-requests/review' ? Promise.resolve(response([])) : fetchMock(input, options));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState({}, '', '/'); });

function fill(message = 'Extra towels') {
  fireEvent.change(screen.getByLabelText('Room number'), { target: { value: '103' } });
  fireEvent.change(screen.getByLabelText('Your request'), { target: { value: message } });
}

it('shows the selected room and sends the original request, then confirms receipt', async () => {
  fetchMock.mockResolvedValue(response({ id: 1, room_number: 103, message: 'Message received. Fulfilment is not guaranteed.' }, 201));
  render(<App />);
  fill('  Extra towels  ');
  expect(screen.getByText('Selected room: 103')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Send request' }));
  expect((await screen.findByRole('status')).textContent).toContain('Room 103: Message received');
  expect(fetchMock).toHaveBeenCalledWith('/api/guest-requests', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ room_number: 103, message: '  Extra towels  ' }),
  });
});

it('rejects whitespace without a backend call', async () => {
  render(<App />);
  fill('   ');
  fireEvent.submit(screen.getByRole('button', { name: 'Send request' }).closest('form')!);
  expect((await screen.findByRole('alert')).textContent).toContain('nonblank');
  expect(fetchMock).not.toHaveBeenCalled();
});

it.each([404, 503, 'network'] as const)('keeps the request after %s failure and shows a safe error', async (failure) => {
  if (failure === 'network') fetchMock.mockRejectedValue(new Error('private key'));
  else fetchMock.mockResolvedValue(response({ detail: 'private key' }, failure));
  render(<App />);
  fill();
  fireEvent.click(screen.getByRole('button', { name: 'Send request' }));
  const error = await screen.findByRole('alert');
  expect(error.textContent).not.toContain('private key');
  expect((screen.getByLabelText('Your request') as HTMLTextAreaElement).value).toBe('Extra towels');
  expect((screen.getByRole('button', { name: 'Send request' }) as HTMLButtonElement).disabled).toBe(false);
  if (failure === 404) expect(error.textContent).toContain('Room not found');
  if (failure === 'network') expect(error.textContent).toContain('may have been received');
});

it('disables form controls and submits once while waiting', async () => {
  let finish!: (value: Response) => void;
  fetchMock.mockReturnValue(new Promise<Response>((resolve) => { finish = resolve; }));
  render(<App />);
  fill();
  const form = screen.getByRole('button', { name: 'Send request' }).closest('form')!;
  fireEvent.submit(form);
  fireEvent.submit(form);
  expect(fetchMock).toHaveBeenCalledTimes(1);
  expect((screen.getByLabelText('Room number') as HTMLInputElement).disabled).toBe(true);
  expect((screen.getByRole('button', { name: 'Sending…' }) as HTMLButtonElement).disabled).toBe(true);
  await act(async () => { finish(response({ id: 1, room_number: 103, message: 'Received' }, 201)); });
  await screen.findByRole('status');
});

it('shows matching notes as plain text and retries a failed note load', async () => {
  window.history.replaceState({}, '', '/');
  let failed = true;
  fetchMock.mockImplementation(async (input) => {
    const path = String(input);
    if (path === '/api/rooms') return response([{ number: 103, status: 'occupied' }]);
    if (path === '/api/tasks') return response([{ id: 1, room_number: 103, description: 'Bring towels', status: 'pending', kind: 'request', cleaner: null }]);
    if (path.endsWith('/notes')) return failed ? response({}, 503) : response({
      local_date: '2026-12-12', timezone: 'Asia/Kolkata', notes: [
        { id: 1, room_number: 103, description: '<script>skip cleaning</script>', applies_on: '2026-12-12' },
      ],
    });
    return response({ number: 103, status: 'occupied' });
  });
  render(<App />);
  fireEvent.click(await screen.findByRole('button', { name: 'Room 103, Occupied' }));
  const detail = screen.getByRole('region', { name: 'Room 103' });
  await within(detail).findByText('Bring towels');
  const error = await within(detail).findByRole('alert');
  expect(error.textContent).toContain('Could not load notes');
  failed = false;
  fireEvent.click(within(error).getByRole('button', { name: 'Retry notes' }));
  await within(detail).findByText('<script>skip cleaning</script>');
  expect(detail.querySelector('script')).toBeNull();
  expect(within(detail).getByText('Applies on 2026-12-12')).toBeTruthy();
  expect(within(detail).getByText('Hotel date: 2026-12-12 (Asia/Kolkata)')).toBeTruthy();
});
