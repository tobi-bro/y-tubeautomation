import { Outlet } from "react-router-dom";
import { Navbar } from "./Navbar";

export function Layout() {
  return (
    <div className="min-h-screen bg-bg text-text relative">
      <Navbar />
      <main className="pt-20 pb-14 px-4 lg:px-8 max-w-7xl mx-auto">
        <Outlet />
      </main>
    </div>
  );
}
