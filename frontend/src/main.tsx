import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Login from "./pages/Login";
import Caja from "./pages/Caja";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/caja" element={<Caja />} />
        <Route path="*" element={<Navigate to="/caja" replace />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
