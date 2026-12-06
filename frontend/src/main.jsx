import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/yatra-one/400.css";
import "@fontsource-variable/hanken-grotesk/wght.css";
import App from "./App.jsx";
import "./App.css";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>
);
