import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "./App";
import { ThemeProvider } from "./hooks/useTheme";
import { Toaster } from "./components/ui/sonner";
import { ErrorBoundary } from "./components/ErrorBoundary";
import "./index.css";

const client = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ErrorBoundary>
    <ThemeProvider>
      <QueryClientProvider client={client}>
        <BrowserRouter><App /></BrowserRouter>
        <Toaster richColors closeButton />
      </QueryClientProvider>
    </ThemeProvider>
    </ErrorBoundary>
  </React.StrictMode>,
);
