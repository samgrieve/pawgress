/**
 * Transient confirmations.
 *
 * The kiosk gives no other feedback that a tap worked — there's no page
 * transition and the numbers change subtly — so every logged action says so
 * out loud, then gets out of the way.
 *
 * A toast can also carry actions, which is what makes one-tap potty logging
 * safe: the row is written immediately and the confirmation is where you undo
 * it or fill in the detail. A toast with actions stays up longer, because
 * three and a half seconds is not enough time to notice a mistake and reach
 * for the button.
 */

import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

type ToastKind = "success" | "error" | "info";

export interface ToastAction {
  label: string;
  onClick: () => void;
}

interface Toast {
  id: number;
  message: string;
  kind: ToastKind;
  actions: ToastAction[];
}

type Push = (message: string, kind?: ToastKind, actions?: ToastAction[]) => void;

const ToastContext = createContext<Push>(() => {});

const VISIBLE_MS = 3500;
const VISIBLE_WITH_ACTIONS_MS = 8000;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const dismiss = useCallback(
    (id: number) => setToasts((current) => current.filter((toast) => toast.id !== id)),
    [],
  );

  const push = useCallback<Push>(
    (message, kind = "success", actions = []) => {
      const id = Date.now() + Math.random();
      setToasts((current) => [...current, { id, message, kind, actions }]);
      window.setTimeout(
        () => dismiss(id),
        actions.length > 0 ? VISIBLE_WITH_ACTIONS_MS : VISIBLE_MS,
      );
    },
    [dismiss],
  );

  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toast-host" role="status" aria-live="polite">
        {toasts.map((toast) => (
          <div key={toast.id} className={`toast toast--${toast.kind}`}>
            <span>{toast.message}</span>
            {toast.actions.length > 0 && (
              <span className="toast__actions">
                {toast.actions.map((action) => (
                  <button
                    key={action.label}
                    type="button"
                    className="toast__action"
                    onClick={() => {
                      dismiss(toast.id);
                      action.onClick();
                    }}
                  >
                    {action.label}
                  </button>
                ))}
              </span>
            )}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
