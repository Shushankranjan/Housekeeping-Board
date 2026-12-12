export type RoomStatus = 'occupied' | 'dirty' | 'ready';
export type Room = { number: number; status: RoomStatus };
export type Task = {
  id: number;
  room_number: number;
  description: string;
  status: 'pending' | 'completed';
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

export async function getRoomDetails(number: number, signal: AbortSignal) {
  const [room, tasks] = await Promise.all([
    get<Room>('/rooms/' + number, signal),
    get<Task[]>('/tasks', signal),
  ]);
  return { room, tasks: tasks.filter((task) => task.room_number === number) };
}
