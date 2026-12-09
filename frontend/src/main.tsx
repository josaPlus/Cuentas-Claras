import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Caja from "./pages/Caja";
import CuentaDetalle from "./pages/CuentaDetalle";
import Login from "./pages/Login";
import Mesa from "./pages/Mesa";
import PagoParte from "./pages/PagoParte";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/caja" element={<Caja />} />
        <Route path="/caja/cuentas/:id" element={<CuentaDetalle />} />
        <Route path="/m/:publicToken" element={<Mesa />} />
        <Route path="/m/:publicToken/p/:shareToken" element={<PagoParte />} />
        <Route path="*" element={<Navigate to="/caja" replace />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
