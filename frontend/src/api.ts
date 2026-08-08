export interface SearchResult {
  catalog_number: string;
  name: string;
  manufacturer: string;
  category: string | null;
  price_amount: number | null;
  price_currency: string | null;
  status: string;
  source: string;
  score: number | null;
  match_type: string;
  reason: string;
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export async function search(params: {
  q?: string;
  manufacturer?: string;
  category?: string;
}): Promise<SearchResult[]> {
  const query = new URLSearchParams();
  if (params.q) query.set("q", params.q);
  if (params.manufacturer) query.set("manufacturer", params.manufacturer);
  if (params.category) query.set("category", params.category);

  const response = await fetch(`${API_BASE_URL}/search?${query.toString()}`);
  if (!response.ok) {
    throw new Error(`Search request failed with status ${response.status}`);
  }
  return response.json();
}

export async function listManufacturers(): Promise<string[]> {
  const response = await fetch(`${API_BASE_URL}/manufacturers`);
  if (!response.ok) return [];
  return response.json();
}

export async function listCategories(): Promise<string[]> {
  const response = await fetch(`${API_BASE_URL}/categories`);
  if (!response.ok) return [];
  return response.json();
}
