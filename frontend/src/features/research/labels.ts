export const usd = (micros: number) => "$" + (micros / 1_000_000).toFixed(2);

export const categories = {
  quote_about: "Quotes about the athlete", quote_by: "The athlete’s own quotes",
  moment: "Famous moments · audio leads", season_stats: "Season stat line",
  game_stats: "Single-game stat line", image: "Tangential image brief", jersey: "Jersey numbers",
  trophies: "Trophy cabinet", timeline: "Career timeline", social: "Tangential social media",
  story: "Stories and unusual facts"
};
