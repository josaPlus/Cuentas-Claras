import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, User } from "../api";

export default function Caja() {
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    api
      .me()
      .then((r) => setUser(r.user))
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) navigate("/login");
      });
  }, [navigate]);

  async function logout() {
    await api.logout();
    navigate("/login");
  }

  if (!user) return <main className="container">Cargando…</main>;

  return (
    <main className="container">
      <header className="row between">
        <h1>Caja</h1>
        <button className="secondary" onClick={logout}>
          Salir
        </button>
      </header>
      <p className="muted">Hola, {user.name}. Aquí verás las cuentas abiertas.</p>
    </main>
  );
}
