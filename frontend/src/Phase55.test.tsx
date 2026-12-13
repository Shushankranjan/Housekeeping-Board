import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import App from './App';

const response = (data: unknown) => new Response(JSON.stringify(data), { status: 200 });
let fetchMock = vi.fn<typeof fetch>();
beforeEach(() => {
  window.history.replaceState({}, '', '/');
  fetchMock = vi.fn<typeof fetch>().mockImplementation(async (input) => {
    const path = String(input);
    if (path === '/api/hotel-date') return response({ local_date: '2026-12-13', timezone: 'Asia/Kolkata' });
    if (path === '/api/rooms') return response([{ number: 105, status: 'dirty' }]);
    if (path === '/api/rooms/105') return response({ number: 105, status: 'dirty' });
    if (path === '/api/tasks' || path === '/api/guest-requests/review') return response([]);
    if (path === '/api/cleaners') return response(['Asha', 'Ben']);
    if (path.endsWith('/notes')) return response({ local_date: '2026-12-13', timezone: 'Asia/Kolkata', notes: [] });
    throw new Error('Unexpected request: ' + path);
  });
  vi.stubGlobal('fetch', fetchMock);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState({}, '', '/'); });

// jsdom checks semantics and focus; real viewport geometry/native popup checks are manual.
it('focuses the single selected-room heading and restores the selected card on close', async () => {
  render(<App />);
  const card = await screen.findByRole('button', { name: 'Room 105, Dirty' });
  expect(card.getAttribute('aria-pressed')).toBe('false');
  fireEvent.click(card);
  const details = screen.getByRole('region', { name: 'Room 105' });
  expect(document.activeElement).toBe(within(details).getByRole('heading', { name: 'Room 105' }));
  expect(card.getAttribute('aria-pressed')).toBe('true');
  const picker = await within(details).findByRole('combobox', { name: 'Cleaner' });
  expect(picker.tagName).toBe('SELECT');
  expect(within(picker).getAllByRole('option', { hidden: true }).map((option) => option.textContent)).toEqual(['Choose', 'Asha', 'Ben']);
  expect(screen.getAllByRole('region', { name: 'Room 105' })).toHaveLength(1);
  fireEvent.click(within(details).getByRole('button', { name: 'Back to board' }));
  expect(document.activeElement).toBe(card);
  expect(card.getAttribute('aria-pressed')).toBe('false');
  expect(screen.queryByRole('region', { name: 'Room 105' })).toBeNull();
  expect(fetchMock.mock.calls.every(([, options]) => !options?.method)).toBe(true);
});

it('keeps outline icons decorative without changing accessible action labels', async () => {
  const view = render(<App />);
  fireEvent.click(await screen.findByRole('button', { name: 'Room 105, Dirty' }));
  await screen.findByRole('button', { name: 'Mark room cleaned' });
  expect(screen.getByRole('link', { name: 'Guest request' }).getAttribute('href')).toBe('/guest');
  const icons = view.container.querySelectorAll('svg');
  expect(icons.length).toBeGreaterThan(0);
  icons.forEach((icon) => {
    expect(icon.getAttribute('aria-hidden')).toBe('true');
    expect(icon.getAttribute('focusable')).toBe('false');
    expect(icon.getAttribute('fill')).toBe('none');
  });
});

it('describes guest fields and preserves the exact backend receipt as plain text', async () => {
  const message = '  Message received.\nFulfilment is not guaranteed. <received>  ';
  fetchMock.mockResolvedValue(response({ id: 8, room_number: 103, message }));
  window.history.replaceState({}, '', '/guest');
  const view = render(<App />);
  const room = screen.getByLabelText('Room number');
  const request = screen.getByLabelText('Your request');
  expect(view.container.querySelector('#' + room.getAttribute('aria-describedby'))).toBeTruthy();
  expect(view.container.querySelector('#' + request.getAttribute('aria-describedby'))).toBeTruthy();
  fireEvent.change(room, { target: { value: '103' } });
  fireEvent.change(request, { target: { value: 'Extra towels' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send request' }));
  const receipt = await screen.findByRole('status');
  expect(receipt.textContent).toBe('Room 103: ' + message);
  expect(receipt.querySelector('.receipt-message')?.textContent).toBe(message);
  expect(receipt.querySelector('received')).toBeNull();
  expect(screen.getByRole('heading', { name: 'Request received' })).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Send request' })).toBeNull();
  expect(fetchMock).toHaveBeenCalledTimes(1);
});


it('opens a mobile room and returns to the board on browser Back', async () => {
  const originalWidth = window.innerWidth;
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: 390 });
  try {
    render(<App />);
    expect(screen.getByRole('heading', { name: 'Housekeeping' })).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Submit guest request' }).getAttribute('href')).toBe('/guest');
    const card = await screen.findByRole('button', { name: 'Room 105, Dirty' });
    fireEvent.click(card);
    expect(screen.getByRole('button', { name: 'Back to rooms' })).toBeTruthy();
    expect(await screen.findByRole('button', { name: 'Mark as cleaned' })).toBeTruthy();
    fireEvent.popState(window);
    expect(screen.queryByRole('region', { name: 'Room 105' })).toBeNull();
    expect(document.activeElement).toBe(card);
  } finally {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: originalWidth });
  }
});
