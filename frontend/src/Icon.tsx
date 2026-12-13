type IconName = 'rooms' | 'arrow-left' | 'arrow-right' | 'check' | 'clock' | 'message' | 'note' | 'alert' | 'chevron' | 'calendar';

const paths: Record<IconName, string> = {
  calendar: 'M7 3v4M17 3v4M4 9h16M5 5h14a1 1 0 0 1 1 1v14H4V6a1 1 0 0 1 1-1Z',
  rooms: 'M3 21V3h12v18M15 9h6v12M7 7h4M7 11h4M7 15h4M7 21v-2h4v2M19 13v2M19 18v1',
  'arrow-left': 'M19 12H5m6-6-6 6 6 6',
  'arrow-right': 'M5 12h14m-6-6 6 6-6 6',
  check: 'm5 12 4 4L19 6',
  clock: 'M12 8v4l3 2M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
  message: 'M21 11.5a8.5 8.5 0 0 1-8.5 8.5H3l2-5a8.5 8.5 0 1 1 16-3.5Z',
  note: 'M14 3H5v18h14V8l-5-5Zm0 0v5h5M8 12h8M8 16h5',
  alert: 'm12 3 10 18H2L12 3Zm0 6v5m0 3v.1',
  chevron: 'm9 5 7 7-7 7',
};

// Icons supplement visible labels and never introduce extra keyboard stops.
export default function Icon({ name }: { name: IconName }) {
  return <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
    <path d={paths[name]} />
  </svg>;
}
