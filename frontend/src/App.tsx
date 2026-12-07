import { Route, Routes } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";
import Dashboard from "./pages/Dashboard";
import ScanPage from "./pages/ScanPage";
import Duplicates from "./pages/Duplicates";
import Cleanup from "./pages/Cleanup";
import EmptyFolders from "./pages/EmptyFolders";
import Similar from "./pages/Similar";
import Analytics from "./pages/Analytics";
import History from "./pages/History";
import SettingsPage from "./pages/SettingsPage";
import { About, Help, NotFound, Privacy, Terms } from "./pages/Docs";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Dashboard />} />
        <Route path="scan" element={<ScanPage />} />
        <Route path="duplicates" element={<Duplicates />} />
        <Route path="large-files" element={<Cleanup kind="large" />} />
        <Route path="junk-files" element={<Cleanup kind="junk" />} />
        <Route path="empty-folders" element={<EmptyFolders />} />
        <Route path="similar" element={<Similar />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="history" element={<History />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="help" element={<Help />} />
        <Route path="about" element={<About />} />
        <Route path="privacy" element={<Privacy />} />
        <Route path="terms" element={<Terms />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
