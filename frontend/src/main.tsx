import "@fontsource-variable/eb-garamond";
import { MutationCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { ApiError } from "./api";
import { App } from "./App";
import { Crash } from "./Crash";
import "./styles.css";

const client: QueryClient = new QueryClient({
  defaultOptions: {
    // Retrying a refused request only delays the message; retry dropped connections once.
    queries: { retry: (n, e) => n < 1 && e instanceof ApiError && e.status === 0 },
  },
  mutationCache: new MutationCache({
    // Any change can free or take slots, so refetch what is on screen.
    onSettled: () => client.invalidateQueries(),
  }),
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <MotionConfig reducedMotion="user" transition={{ duration: 0.2 }}>
        <BrowserRouter basename="/app">
          <Crash>
            <App />
          </Crash>
        </BrowserRouter>
      </MotionConfig>
    </QueryClientProvider>
  </StrictMode>,
);
