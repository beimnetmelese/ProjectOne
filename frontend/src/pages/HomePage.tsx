import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, MapPin, Search, ShieldCheck, Sparkles, Star } from 'lucide-react';
import { apiRequest, unwrapList } from '../api/client';
import { Hotel } from '../types';

export const HomePage: React.FC = () => {
  const [hotels, setHotels] = useState<Hotel[]>([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [minRating, setMinRating] = useState('');

  const fetchHotels = async (q = query, rating = minRating) => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (q.trim()) params.set('q', q.trim());
      if (rating) params.set('min_rating', rating);
      const data = await apiRequest<Hotel[] | { results: Hotel[] }>(`/api/hotels/public/?${params.toString()}`);
      setHotels(unwrapList(data));
    } catch {
      setHotels([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHotels('', '');
  }, []);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    fetchHotels(query, minRating);
  };

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Hero */}
      <section className="relative overflow-hidden bg-slate-900 py-20 text-white">
        <div
          className="absolute inset-0 bg-cover bg-center opacity-30"
          style={{
            backgroundImage:
              "url('https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?auto=format&fit=crop&w=1800&q=80')",
          }}
        />
        <div className="absolute inset-0 bg-gradient-to-t from-slate-900 via-slate-900/75 to-slate-900/40" />

        <div className="relative mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-3xl">
            <span className="inline-flex items-center gap-2 rounded-full border border-amber-400/30 bg-amber-400/10 px-3.5 py-1 text-xs font-semibold uppercase tracking-wider text-amber-300">
              <ShieldCheck className="h-4 w-4" />
              Enterprise-Grade Multi-Hotel Platform
            </span>
            <h1 className="font-display mt-5 text-4xl font-bold tracking-tight text-white sm:text-5xl lg:text-6xl">
              Curated luxury stays, <span className="text-amber-400">secured end-to-end.</span>
            </h1>
            <p className="mt-4 max-w-2xl text-base text-slate-300 sm:text-lg">
              Discover vetted hotels across East Africa and beyond. Instant room availability, encrypted guest
              reservations, and isolated multi-hotel operations.
            </p>
          </div>

          <form
            onSubmit={handleSearch}
            className="mt-10 grid gap-3 rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md sm:grid-cols-12"
          >
            <div className="relative sm:col-span-6">
              <Search className="pointer-events-none absolute left-3.5 top-3.5 h-5 w-5 text-slate-300" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search by city, country, or hotel name..."
                className="w-full rounded-xl bg-white px-11 py-3 text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-amber-500"
              />
            </div>
            <div className="sm:col-span-3">
              <select
                value={minRating}
                onChange={(e) => setMinRating(e.target.value)}
                aria-label="Minimum star rating"
                className="w-full rounded-xl bg-white px-4 py-3 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500"
              >
                <option value="">Any Star Rating</option>
                <option value="5">5 Stars Only</option>
                <option value="4">4+ Stars</option>
                <option value="3">3+ Stars</option>
              </select>
            </div>
            <div className="sm:col-span-3">
              <button
                type="submit"
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-amber-500 px-6 py-3 text-sm font-bold text-slate-950 transition hover:bg-amber-400"
              >
                <Sparkles className="h-4 w-4" />
                Explore Hotels
              </button>
            </div>
          </form>
        </div>
      </section>

      {/* Hotel Grid */}
      <main className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-display text-2xl font-bold text-slate-900 sm:text-3xl">
              Featured Approved Properties
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              Every property operates in a verified, tenant-isolated management environment.
            </p>
          </div>
          <span className="text-sm font-medium text-slate-500">{hotels.length} properties available</span>
        </div>

        {loading ? (
          <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-96 animate-pulse rounded-2xl bg-slate-200" />
            ))}
          </div>
        ) : hotels.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
            <p className="text-base font-medium text-slate-700">No hotels matched your search criteria.</p>
            <button
              type="button"
              onClick={() => {
                setQuery('');
                setMinRating('');
                fetchHotels('', '');
              }}
              className="mt-4 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
            >
              Reset Filters
            </button>
          </div>
        ) : (
          <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-3">
            {hotels.map((hotel) => (
              <article
                key={hotel.id}
                className="group flex flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-xl"
              >
                <div className="relative h-56 overflow-hidden bg-slate-200">
                  <img
                    src={hotel.display_image || hotel.cover_image_url}
                    alt={hotel.name}
                    className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
                  />
                  <div className="absolute left-3 top-3 flex items-center gap-1 rounded-full bg-slate-900/85 px-3 py-1 text-xs font-semibold text-amber-400 backdrop-blur-sm">
                    <Star className="h-3.5 w-3.5 fill-amber-400" />
                    {hotel.star_rating}.0
                  </div>
                  <div className="absolute right-3 top-3 rounded-full bg-white/90 px-2.5 py-1 text-xs font-semibold text-slate-800 backdrop-blur-sm">
                    {hotel.available_rooms_count ?? 0} rooms ready
                  </div>
                </div>

                <div className="flex flex-1 flex-col p-6">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-amber-700">
                    <MapPin className="h-3.5 w-3.5" />
                    {hotel.city}, {hotel.country}
                  </div>
                  <h3 className="mt-1.5 text-xl font-bold text-slate-900">{hotel.name}</h3>
                  <p className="mt-2 line-clamp-2 text-sm text-slate-600">{hotel.description}</p>

                  <div className="mt-4 flex flex-wrap gap-1.5">
                    {(hotel.amenities || []).slice(0, 3).map((a) => (
                      <span
                        key={a}
                        className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600"
                      >
                        {a}
                      </span>
                    ))}
                  </div>

                  <div className="mt-auto flex items-center justify-between border-t border-slate-100 pt-5">
                    <div>
                      <span className="text-xs text-slate-500">From</span>
                      <p className="text-lg font-bold text-slate-900">
                        \${hotel.min_price ?? 0}
                        <span className="text-xs font-normal text-slate-500"> / night</span>
                      </p>
                    </div>
                    <Link
                      to={`/hotels/${hotel.slug}`}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-amber-600"
                    >
                      View Rooms
                      <ArrowRight className="h-4 w-4" />
                    </Link>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </main>
    </div>
  );
};
