import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Card, PageHeader } from "../components/common";
import { APP_VERSION } from "../layouts/AppLayout";

const Doc = ({ title, children }: { title: string; children: ReactNode }) => (
  <><PageHeader title={title} /><Card className="max-w-3xl space-y-3 p-4 text-sm leading-relaxed sm:p-5">{children}</Card></>
);
const Draft = () => <p className="rounded border border-border bg-[var(--warning-bg)] p-2 text-warning">DRAFT. Owner and legal review required. No company, contact or jurisdiction details have been supplied.</p>;

export const Help = () => (
  <Doc title="Help">
    <h3 className="font-medium">How to remove duplicates safely</h3>
    <ol className="list-decimal pl-5"><li>Scan a folder on the Scan Files page.</li><li>Open Duplicates and compare copies in a group.</li><li>Tick only the copies you want to remove. The suggested keep copy cannot be ticked.</li><li>Review the deletion, confirm, and the files move to the Recycle Bin.</li></ol>
    <h3 className="font-medium">Device compatibility</h3>
    <p>ARS Scan Detector has two parts, and they have different requirements.</p>
    <p><strong>1. The web interface (what you see).</strong> The screens are laid out for phones, tablets, laptops and desktops: a slide-out menu on narrow screens, card lists instead of wide tables, and charts that resize. This describes the layout only.</p>
    <p><strong>2. The local scanner (what reads your files).</strong> It runs on the Windows computer where ARS Scan Detector is installed and only accepts connections from that same computer (127.0.0.1). It is the part that scans folders, hashes files and moves duplicates to the Recycle Bin.</p>
    <div className="overflow-x-auto"><table className="w-full min-w-[420px] text-left"><thead><tr className="border-b border-border"><th scope="col" className="py-1 pr-3 font-medium">Where you open the page</th><th scope="col" className="py-1 pr-3 font-medium">Layout</th><th scope="col" className="py-1 font-medium">Scanning</th></tr></thead>
      <tbody className="divide-y divide-border">
        <tr><td className="py-1 pr-3">Windows laptop or desktop (the installed app)</td><td className="py-1 pr-3">Designed for</td><td className="py-1">Supported: scans this computer's folders</td></tr>
        <tr><td className="py-1 pr-3">MacBook / Mac desktop</td><td className="py-1 pr-3">Designed for</td><td className="py-1">Not verified: the packaged scanner and the Recycle Bin wording target Windows</td></tr>
        <tr><td className="py-1 pr-3">Android or iPhone / iPad (phone or tablet)</td><td className="py-1 pr-3">Designed for, not yet tested on real devices</td><td className="py-1">Not supported: cannot scan the device's own storage or reach the scanner on your PC</td></tr>
      </tbody></table></div>
    <p>Layout support does not mean scanning support. Folder paths you type are always read on the computer that runs the scanner, never on the phone or tablet showing the page. Uploading individual files from a phone or tablet, and the “Choose folder” button on touch devices, have not been tested.</p>
    <h3 className="font-medium">FAQ</h3>
    <p><strong>How are duplicates detected?</strong> By identical SHA-256 content hash. File names and folders are ignored. This is ordinary hashing, not AI.</p>
    <p><strong>Can ARS delete permanently?</strong> No. Files are only moved to the Recycle Bin, and each file is re-checked first.</p>
    <p><strong>Are my files uploaded?</strong> No. Scanning and storage stay on this computer.</p>
    <p><strong>Why do I type a folder path?</strong> A web page cannot read a full path from a folder picker. A desktop launcher with a native dialog is planned.</p>
  </Doc>
);
export const About = () => (
  <Doc title="About ARS Scan Detector">
    <p>Version {APP_VERSION} (pre-release). A local, privacy-first file and folder scanning and detection system for Windows: exact duplicate detection and similar-document detection.</p>
    <p>Built with React, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Recharts and Lucide icons, talking to a local FastAPI backend with SQLite. Check each package license in its repository before redistribution.</p>
    <p><Link className="text-primary underline" to="/privacy">Privacy Policy</Link> | <Link className="text-primary underline" to="/terms">Terms and Conditions</Link></p>
  </Doc>
);
export const Privacy = () => (
  <Doc title="Privacy Policy"><Draft />
    <p>ARS Scan Detector reads files in folders you choose and computes SHA-256 hashes on your computer. File contents are not uploaded and are not stored.</p>
    <p>The local database stores scan metadata: folder, file names and paths, sizes, modification times, hashes of duplicate files, scan errors and deletion records. It stays on your computer until you clear history in Settings.</p>
    <p>This interface loads no analytics, advertising or external fonts. Third-party software dependencies run locally. Contact details: TO BE PROVIDED BY OWNER.</p>
  </Doc>
);
export const Terms = () => (
  <Doc title="Terms and Conditions"><Draft />
    <p>You are responsible for the files you choose to remove. Review every deletion before confirming.</p>
    <p>Removed files are moved to the Windows Recycle Bin. Recovery may not be possible on network drives, some external drives, or if the Recycle Bin is emptied or disabled.</p>
    <p>The software is pre-release and provided as is, without warranty, to the extent permitted by law. License, ownership and liability terms: TO BE PROVIDED BY OWNER.</p>
  </Doc>
);
export const NotFound = () => <Doc title="Page not found"><p>That page does not exist. <Link className="text-primary underline" to="/">Return to the dashboard</Link>.</p></Doc>;
