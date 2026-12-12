export type RoomStatus = 'occupied' | 'dirty' | 'ready';
export type Room = { number: number; status: RoomStatus };
export type Task = {
  id: number;
  room_number: number;
  description: string;
  status: 'pending' | 'completed';
  kind: 'request' | 'cleaning';
  cleaner: string | null;
};

async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch('/api' + path, { signal });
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
    response = await fetch('/api/rooms/' + number + '/' + action, {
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
