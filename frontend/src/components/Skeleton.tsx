export function SkeletonCard() {
  return (
    <div className="card rounded-3xl p-5 animate-pulse space-y-4">
      <div className="h-4 bg-white/10 rounded w-1/3" />
      <div className="h-8 bg-white/10 rounded w-1/2" />
      <div className="h-3 bg-white/5 rounded w-2/3" />
    </div>
  );
}

export function SkeletonGrid({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
      {Array.from({ length: count }).map((_, i) => (
        <SkeletonCard key={i} />
      ))}
    </div>
  );
}

export function SkeletonClipGrid({ count = 3 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="card rounded-3xl p-4 animate-pulse space-y-4">
          <div className="aspect-[9/16] max-h-72 w-full bg-white/10 rounded-2xl" />
          <div className="h-4 bg-white/10 rounded w-3/4" />
          <div className="h-3 bg-white/5 rounded w-full" />
          <div className="h-9 bg-white/10 rounded-xl w-full" />
        </div>
      ))}
    </div>
  );
}
