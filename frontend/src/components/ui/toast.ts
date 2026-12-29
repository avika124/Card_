/** Brief messages raised from anywhere in the app. Shown by <Toaster />. */
export interface ToastMessage {
  id: number;
  kind: "success" | "error";
  title: string;
  description?: string;
}

// A tiny store so any code (not only components) can raise a message.
let messages: ToastMessage[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function emit(next: ToastMessage[]) {
  messages = next;
  listeners.forEach((listener) => listener());
}

function push(kind: ToastMessage["kind"], title: string, description?: string) {
  emit([...messages, { id: nextId++, kind, title, description }]);
}

/** Brief confirmation that something happened, or that it failed. */
export const toast = {
  success: (title: string, description?: string) => push("success", title, description),
  error: (title: string, description?: string) => push("error", title, description),
};

export function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export const current = () => messages;

export function dismiss(id: number) {
  emit(messages.filter((item) => item.id !== id));
}
