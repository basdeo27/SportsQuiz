import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

const rootElement = document.getElementById("root");
if (!rootElement) {
  throw new Error("Root element not found");
}

const root = createRoot(rootElement);
if (location.pathname.replace(/\/$/, "") === "/admin") {
  document.title = "Site overview · funsportsquiz.com";
  import("./Admin").then(({ Admin }) => root.render(<Admin />))
    .catch(() => { rootElement.textContent = "Dashboard could not load. Refresh to try again."; });
} else {
  root.render(<App />);
  void import("./traffic").then(({ recordVisit }) => recordVisit()).catch(() => {});
}
