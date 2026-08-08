import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import * as api from "./api";

vi.mock("./api");

const mockedApi = vi.mocked(api);

const sampleResult: api.SearchResult = {
  catalog_number: "NO-10316",
  name: "Kit do izolacji RNA z krwi",
  manufacturer: "NovaGen Labs",
  category: "Reagents",
  price_amount: 199.5,
  price_currency: "PLN",
  status: "active",
  source: "catalog",
  score: 0.8,
  match_type: "semantic",
  reason: "Semantic similarity 0.80 to 'kit do izolacji RNA z krwi'.",
};

beforeEach(() => {
  mockedApi.listManufacturers.mockResolvedValue(["NovaGen Labs"]);
  mockedApi.listCategories.mockResolvedValue(["Reagents"]);
  mockedApi.search.mockResolvedValue([sampleResult]);
});

describe("App", () => {
  it("loads filters and runs an initial search on mount", async () => {
    render(<App />);

    await waitFor(() => expect(mockedApi.search).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Kit do izolacji RNA z krwi/)).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "NovaGen Labs" })).toBeInTheDocument();
  });

  it("re-runs search with the typed query and selected manufacturer on submit", async () => {
    const user = userEvent.setup();
    render(<App />);
    await waitFor(() => expect(mockedApi.search).toHaveBeenCalledTimes(1));

    await user.type(screen.getByPlaceholderText(/Catalog number/i), "NO-10316");
    await user.selectOptions(screen.getByDisplayValue("All manufacturers"), "NovaGen Labs");
    await user.click(screen.getByRole("button", { name: /search/i }));

    await waitFor(() => expect(mockedApi.search).toHaveBeenCalledTimes(2));
    expect(mockedApi.search).toHaveBeenLastCalledWith(
      expect.objectContaining({ q: "NO-10316", manufacturer: "NovaGen Labs" })
    );
  });

  it("shows an error message when the search request fails", async () => {
    mockedApi.search.mockReset();
    mockedApi.search.mockRejectedValueOnce(new Error("Search request failed with status 500"));

    render(<App />);

    expect(await screen.findByText(/Error: Search request failed/)).toBeInTheDocument();
  });

  it("shows an empty-state message when there are no results", async () => {
    mockedApi.search.mockReset();
    mockedApi.search.mockResolvedValueOnce([]);

    render(<App />);

    expect(await screen.findByText(/No results\./)).toBeInTheDocument();
  });
});
