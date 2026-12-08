import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import "../styles/main.css";
import "../styles/layout.css";
import "../styles/components.css";
import "../styles/monitor.css";

createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
