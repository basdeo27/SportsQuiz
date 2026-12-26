import theme from "../../src/main/resources/branding/theme.json";

export function SiteBrand({ onHome }: { onHome?: () => void }) {
  const wordmark = <>{theme.name}<span>{theme.suffix}</span></>;
  const props = { className: "brand", "aria-label": `${theme.name}${theme.suffix} home` };
  return onHome
    ? <button {...props} type="button" onClick={onHome}>{wordmark}</button>
    : <a {...props} href="/">{wordmark}</a>;
}
