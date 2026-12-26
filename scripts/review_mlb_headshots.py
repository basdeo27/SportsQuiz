"""Print a browser contact sheet of the playable 2026 NBA, MLB, NFL, NHL or EPL portraits."""
import argparse
from html import escape
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--league', choices=['NBA', 'MLB', 'NFL', 'NHL', 'EPL'], default='MLB')
    league = parser.parse_args().league
    players = json.loads((ROOT / f'src/main/resources/data/faces/2026/{league.lower()}.json').read_text())
    print("""<!doctype html><meta charset="utf-8"><title>MLB 2026 portrait review</title>
<style>
body{font:16px system-ui;margin:2rem;background:#f6f8fb;color:#132840}
header{position:sticky;top:0;background:white;padding:1rem}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:1rem}
figure{margin:0;text-align:center;padding:8px;background:white}
img{width:140px;height:140px;object-fit:contain}
.failed{background:#ffd7d7}small{display:block}
</style><header>MLB 2026 · <span id="status"></span>
<label><input type="checkbox" onchange="document.querySelectorAll('figure').forEach(f=>f.hidden=this.checked&&!f.classList.contains('failed'))"> Show failed only</label>
</header><main>""".replace("MLB", league))
    for player in players:
        url = escape(player['headshotUrl'])
        print(f'<figure><a href="{url}"><img data-url="{url}" alt=""></a>'
              f'<figcaption>{escape(player["name"])}<small>{escape(player["team"])}</small>'
              f'<small>{escape(player["id"])}</small></figcaption></figure>')
    print("""</main><script>
const images = [...document.images], total = images.length;
let loaded = 0, failed = 0;
async function review(){
  while(images.length){
    const img = images.shift();
    img.src = img.dataset.url;
    try {
      await img.decode();
      loaded++;
    } catch {
      failed++;
      img.closest('figure').classList.add('failed');
      img.closest('figure').hidden = false;
    }
    document.querySelector('#status').textContent =
      loaded+' loaded, '+failed+' failed, '+(total-loaded-failed)+' pending. Check for placeholders and wrong faces visually.';
  }
}
for(let i=0;i<6;i++) review();
</script>""")


if __name__ == '__main__':
    main()
