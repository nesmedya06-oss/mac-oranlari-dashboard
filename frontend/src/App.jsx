import MacDashboard from "./MacDashboard.jsx";

export default function App() {
  const apiUrl = import.meta.env.VITE_API_URL || "http://localhost:8000";
  return <MacDashboard apiUrl={apiUrl} />;
}
