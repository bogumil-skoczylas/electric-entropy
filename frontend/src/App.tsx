import { useEffect, useState } from "react";
import { listCategories, listManufacturers, search, SearchResult } from "./api";

function formatPrice(amount: number | null, currency: string | null): string {
  if (amount === null) return "—";
  return `${amount.toFixed(2)} ${currency ?? ""}`.trim();
}

function ResultCard({ result }: { result: SearchResult }) {
  return (
    <div className="result-card">
      <div className="result-header">
        <h3>
          {result.name} <span className="catalog-number">({result.catalog_number})</span>
        </h3>
        <span className={`score-badge ${result.match_type}`}>
          {result.score === null ? result.match_type : `${result.match_type} · ${result.score.toFixed(2)}`}
        </span>
      </div>
      <p className="result-meta">
        {result.manufacturer} · {result.category ?? "Uncategorized"} · {formatPrice(result.price_amount, result.price_currency)}
        {result.status !== "active" && ` · ${result.status}`}
      </p>
      <p className="result-reason">{result.reason}</p>
    </div>
  );
}

export default function App() {
  const [query, setQuery] = useState("");
  const [manufacturer, setManufacturer] = useState("");
  const [category, setCategory] = useState("");
  const [manufacturers, setManufacturers] = useState<string[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listManufacturers().then(setManufacturers);
    listCategories().then(setCategories);
  }, []);

  async function runSearch() {
    setLoading(true);
    setError(null);
    try {
      const data = await search({ q: query || undefined, manufacturer: manufacturer || undefined, category: category || undefined });
      setResults(data);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    runSearch();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="container">
      <h1>Product Catalog Search</h1>
      <form
        className="search-bar"
        onSubmit={(e) => {
          e.preventDefault();
          runSearch();
        }}
      >
        <input
          type="text"
          placeholder="Catalog number or free-text query (e.g. NO-10316, kit do izolacji RNA)"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <select value={manufacturer} onChange={(e) => setManufacturer(e.target.value)}>
          <option value="">All manufacturers</option>
          {manufacturers.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
        <select value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <button type="submit">Search</button>
      </form>

      {loading && <p className="empty-state">Searching…</p>}
      {error && <p className="empty-state">Error: {error}</p>}
      {!loading && !error && results.length === 0 && <p className="empty-state">No results.</p>}
      {results.map((r) => (
        <ResultCard key={r.catalog_number} result={r} />
      ))}
    </div>
  );
}
