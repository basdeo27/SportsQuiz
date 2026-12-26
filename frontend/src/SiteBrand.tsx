export function SiteBrand({ onHome }: { onHome?: () => void }) {
  const wordmark = <>funsportsquiz<span>.com</span></>;
  const props = { className: "brand", "aria-label": "funsportsquiz.com home" };
  return onHome
    ? <button {...props} type="button" onClick={onHome}>{wordmark}</button>
    : <a {...props} href="/">{wordmark}</a>;
}
