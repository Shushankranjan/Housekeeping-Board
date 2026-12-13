// Public build-time URL only; secrets must never use the VITE_ prefix.
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/+$/, '');

export type RoomStatus = 'occupied' | 'dirty' | 'ready';
export type Room = { number: number; status: RoomStatus; expected_arrival_date?: string | null };
export type HotelDate = { local_date: string; timezone: string };

export function getHotelDate(signal: AbortSignal) {
  return get<HotelDate>('/hotel-date', signal);
}
export type Task = {
  id: number;
  room_number: number;
  description: string;
  status: 'pending' | 'completed';
  kind: 'request' | 'cleaning';
  cleaner: string | null;
};

async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(API_BASE_URL + path, { signal });
  if (!response.ok) {
    // Keep server internals and proxy error pages out of the interface.
    throw new Error('Request failed');
  }
  return response.json() as Promise<T>;
}

export function getRooms(signal: AbortSignal) {
  return get<Room[]>('/rooms', signal);
}

export function getCleaners(signal: AbortSignal) {
  return get<string[]>('/cleaners', signal);
}

export async function saveRoomAction(number: number, action: 'checkout' | 'clean' | 'cleaner', cleaner?: string) {
  let response: Response;
  try {
    response = await fetch(API_BASE_URL + '/rooms/' + number + '/' + action, {
      method: action === 'cleaner' ? 'PUT' : 'POST',
      ...(action === 'cleaner' ? {
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cleaner }),
      } : {}),
    });
  } catch {
    throw new Error('Could not save. Reload details to confirm the room state before trying again.');
  }
  if (!response.ok) {
    // Only show known, safe errors; never display raw proxy or server output.
    if (response.status === 409) throw new Error('The room status changed. Reload details before trying again.');
    if (response.status === 404) throw new Error('This room was not found. Reload the board.');
    throw new Error('Could not save. Reload details to confirm the room state before trying again.');
  }
}

export async function getRoomDetails(number: number, signal: AbortSignal) {
  const [room, tasks] = await Promise.all([
    get<Room>('/rooms/' + number, signal),
    get<Task[]>('/tasks', signal),
  ]);
  return { room, tasks: tasks.filter((task) => task.room_number === number) };
}

export async function completeTask(number: number, id: number) {
  let response: Response;
  try {
    response = await fetch(API_BASE_URL + '/rooms/' + number + '/tasks/' + id + '/complete', { method: 'POST' });
  } catch {
    throw new Error('Could not complete task. Reload details to confirm its status before trying again.');
  }
  if (response.status === 404) throw new Error('Room or task not found. Reload details.');
  if (response.status === 409) throw new Error('This task can no longer be completed here. Reload details.');
  if (!response.ok) throw new Error('Could not complete task. Reload details to confirm its status before trying again.');
}

export type RoomNotes = {
  local_date: string; timezone: string;
  notes: { id: number; room_number: number; description: string; applies_on: string | null }[];
};

export function getRoomNotes(number: number, signal: AbortSignal) {
  return get<RoomNotes>('/rooms/' + number + '/notes', signal);
}

export async function submitGuestRequest(room_number: number, message: string): Promise<{
  id: number; room_number: number; message: string;
}> {
  let response: Response;
  try {
    response = await fetch(API_BASE_URL + '/guest-requests', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ room_number, message }),
    });
  } catch {
    throw new Error('Could not confirm receipt. Your message may have been received; avoid sending it again immediately.');
  }
  if (response.status === 404) throw new Error('Room not found. Check your room number.');
  if (response.status === 409) throw new Error('Guest requests are only available for occupied rooms.');
  if (response.status === 422) {
    const roomError = 'Requests can only be made for Room ' + room_number;
    // Display only this known backend error, never arbitrary server output.
    const body: unknown = await response.json().catch(() => null);
    if (body && typeof body === 'object' && 'detail' in body && body.detail === roomError) {
      throw new Error(roomError);
    }
    throw new Error('Enter a room number and a nonblank request.');
  }
  if (!response.ok) throw new Error('Could not confirm receipt. Please try again later.');
  try {
    return await response.json();
  } catch {
    throw new Error('Could not confirm receipt. Your message may have been received; avoid sending it again immediately.');
  }
}

export type ReviewRequest = {
  id: number; room_number: number; message: string; status: 'review' | 'processing';
};

export function getReviewRequests(signal: AbortSignal) {
  return get<ReviewRequest[]>('/guest-requests/review', signal);
}
