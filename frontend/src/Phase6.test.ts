import { afterEach, expect, it, vi } from 'vitest';

afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals(); vi.resetModules(); });

it.each([
  ['', '/api'],
  ['https://housekeeping-api.example', 'https://housekeeping-api.example'],
  ['https://housekeeping-api.example/', 'https://housekeeping-api.example'],
])('routes every API operation with configured base %s', async (configured, base) => {
  vi.stubEnv('VITE_API_BASE_URL', configured);
  vi.resetModules();
  const request = vi.fn<typeof fetch>().mockImplementation(async (input) => {
    const data = String(input).endsWith('/tasks') ? [] : {};
    return new Response(JSON.stringify(data), { status: 200 });
  });
  vi.stubGlobal('fetch', request);
  const api = await import('./api');
  const signal = new AbortController().signal;
  await api.getHotelDate(signal);
  await api.getRooms(signal);
  await api.getCleaners(signal);
  await api.getRoomDetails(103, signal);
  await api.getRoomNotes(103, signal);
  await api.getReviewRequests(signal);
  await api.saveRoomAction(103, 'checkout');
  await api.saveRoomAction(103, 'cleaner', 'Asha');
  await api.saveRoomAction(103, 'clean');
  await api.submitGuestRequest(103, 'Extra towels');
  expect(request.mock.calls.map(([url]) => url)).toEqual([
    base + '/hotel-date', base + '/rooms', base + '/cleaners', base + '/rooms/103', base + '/tasks',
    base + '/rooms/103/notes', base + '/guest-requests/review',
    base + '/rooms/103/checkout', base + '/rooms/103/cleaner',
    base + '/rooms/103/clean', base + '/guest-requests',
  ]);
  expect(request.mock.calls[8][1]).toMatchObject({
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ cleaner: 'Asha' }),
  });
  expect(request.mock.calls[10][1]).toMatchObject({
    method: 'POST', body: JSON.stringify({ room_number: 103, message: 'Extra towels' }),
  });
});

it('keeps remote server details out of production guest errors', async () => {
  vi.stubEnv('VITE_API_BASE_URL', 'https://housekeeping-api.example');
  vi.resetModules();
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('private detail', { status: 503 })));
  const api = await import('./api');
  await expect(api.submitGuestRequest(103, 'Extra towels'))
    .rejects.toThrow('Could not confirm receipt. Please try again later.');
});
