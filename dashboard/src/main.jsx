import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Renderer } from "@openuidev/react-lang";
import { library } from "./library.jsx";
import "./page.css";
import { program } from "./program.js";

async function call(path, options) {
  const res = await fetch(path, options);
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

const tools = {
  get_data: () => call("/api/data"),
  act: ({ action, ref }) =>
    call("/api/action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, ref }),
    }),
};

// OpenUI hands link clicks to the host page. Only web addresses and our own CVs.
function onAction(event) {
  if (event.type !== "open_url") return;
  const url = new URL(event.params.url, location.href);
  if (url.protocol === "https:" || url.protocol === "http:") window.open(url, "_blank", "noopener,noreferrer");
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <Renderer
      response={program}
      library={library}
      toolProvider={tools}
      onAction={onAction}
      onError={(errors) => errors.length && console.error("openui", JSON.stringify(errors))}
    />
  </StrictMode>,
);
