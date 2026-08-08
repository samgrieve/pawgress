/**
 * Routing and the two gates every screen sits behind: is this instance
 * password protected, and has it been set up yet.
 *
 * The NFC and confirm routes deliberately render outside the tabbed layout —
 * they're single-purpose pages reached by tapping a phone against a sticker or
 * a link in a push notification, and a navigation bar would only invite
 * wandering off mid-task.
 */

import { NavLink, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";

import { useStatus } from "./api/StatusProvider";
import { Admin } from "./routes/Admin";
import { Confirm } from "./routes/Confirm";
import { Health } from "./routes/Health";
import { History } from "./routes/History";
import { Kiosk } from "./routes/Kiosk";
import { Login } from "./routes/Login";
import { NfcFeed } from "./routes/NfcFeed";
import { NfcPotty } from "./routes/NfcPotty";
import { NfcWalk } from "./routes/NfcWalk";
import { Setup } from "./routes/Setup";
import { Stats } from "./routes/Stats";

const TABS = [
  { to: "/", icon: "🐾", label: "Today" },
  { to: "/health", icon: "🩺", label: "Health" },
  { to: "/stats", icon: "📊", label: "Stats" },
  { to: "/history", icon: "🕘", label: "History" },
  { to: "/admin", icon: "⚙️", label: "Settings" },
];

function Layout() {
  return (
    <div className="app">
      <main className="app__main">
        <Outlet />
      </main>
      <nav className="nav">
        {TABS.map((tab) => (
          <NavLink key={tab.to} to={tab.to} end={tab.to === "/"} className="nav__item">
            <span className="nav__icon" aria-hidden="true">
              {tab.icon}
            </span>
            {tab.label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

export function App() {
  const { status, loading, locked, error } = useStatus();
  const location = useLocation();

  // The confirm link must work on a phone that has never logged in, standing
  // in a field — it is never gated and never waits on status.
  if (location.pathname.startsWith("/confirm/")) {
    return (
      <Routes>
        <Route path="/confirm/:token" element={<Confirm />} />
      </Routes>
    );
  }

  if (locked) return <Login />;

  if (loading) {
    return (
      <div className="solo center">
        <p className="muted">Loading…</p>
      </div>
    );
  }

  if (!status) {
    return (
      <div className="solo center">
        <h1>Can't reach Pawgress</h1>
        <p className="muted">{error ?? "The server isn't responding."}</p>
      </div>
    );
  }

  if (!status.setup_complete && location.pathname !== "/setup") {
    return <Navigate to="/setup" replace />;
  }

  return (
    <Routes>
      <Route path="/setup" element={<Setup />} />
      <Route path="/nfc/feed" element={<NfcFeed />} />
      <Route path="/nfc/walk" element={<NfcWalk />} />
      <Route path="/nfc/potty" element={<NfcPotty />} />
      <Route element={<Layout />}>
        <Route path="/" element={<Kiosk />} />
        <Route path="/health" element={<Health />} />
        <Route path="/stats" element={<Stats />} />
        <Route path="/history" element={<History />} />
        <Route path="/admin" element={<Admin />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
