import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { App } from "./App";
import { StatusProvider } from "./api/StatusProvider";
import { ToastProvider } from "./components/Toast";
import "./styles/global.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <StatusProvider>
          <App />
        </StatusProvider>
      </ToastProvider>
    </BrowserRouter>
  </StrictMode>,
);
