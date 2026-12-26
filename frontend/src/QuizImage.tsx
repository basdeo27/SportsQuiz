import portraits from "./nhlPortraits.json";

const espnIds: Record<string, string> = portraits;

export function QuizImage({ src, alt }: { src: string; alt: string }) {
  const id = espnIds[src];
  if (!id) return <img src={src} alt={alt} />;

  const preferred = `https://a.espncdn.com/i/headshots/nhl/players/full/${id}.png`;
  return (
    <img
      key={src}
      src={preferred}
      alt={alt}
      onError={({ currentTarget }) => {
        if (currentTarget.src === preferred) currentTarget.src = src;
      }}
    />
  );
}
