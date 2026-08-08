import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
import "@testing-library/jest-dom/vitest";

// Explicit unmount between tests: auto-cleanup relies on global test hooks,
// which aren't registered since this project uses explicit vitest imports.
afterEach(() => {
  cleanup();
});
