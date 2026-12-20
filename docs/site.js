const byId = id => document.getElementById(id);
const player = byId('player'), kind = byId('kind'), rooms = byId('rooms');
const list = byId('list'), output = byId('output'), search = byId('search');
let data, boxes;
const number = new Intl.NumberFormat('en', { maximumFractionDigits: 2 });

function bestTeams(rows) {
  if (rooms.value === '1') return rows.slice(0, 1);
  let best = [], total = -Infinity;
  // Descending rates bound every remaining pair, including ties.
  for (let i = 0; i + 1 < rows.length; i++) {
    const a = rows[i];
    if (a[0] + rows[i + 1][0] <= total) break;
    const used = new Set(a.slice(1));
    for (let j = i + 1; j < rows.length; j++) {
      const b = rows[j], score = a[0] + b[0];
      if (score <= total) break;
      if (used.has(b[1]) || used.has(b[2]) || used.has(b[3])) continue;
      best = [a, b];
      total = score;
      break;
    }
  }
  return best;
}

function render() {
  if (!data) return;
  const enabled = boxes.map(box => box.checked);
  byId('count').textContent = enabled.filter(Boolean).length + ' / ' + boxes.length;
  const rows = data.teams[kind.value].filter(([,a,b,c]) => enabled[a] && enabled[b] && enabled[c]);
  const teams = bestTeams(rows);
  output.replaceChildren();
  if (!teams.length) {
    output.textContent = 'No complete assignment. Select more eligible operators or try a different room setting.';
    return;
  }
  const unit = kind.value === 'Gold' ? 'gold bars' : kind.value;
  const heading = document.createElement('h2');
  heading.textContent = number.format(teams.reduce((sum,t) => sum + t[0], 0)) + ' ' + unit + ' per day';
  output.append(heading);
  teams.forEach(([rate,...members], i) => {
    const card = document.createElement('article');
    card.className = 'team';
    const title = document.createElement('h3');
    title.textContent = 'Room ' + (i+1) + ' · ' + number.format(rate) + ' ' + unit;
    card.append(title);
    for (const id of members) {
      const name = document.createElement('span');
      const [elite, level] = data.promotions[id];
      name.textContent = data.names[id] + ' · E' + elite + ' Lv ' + level;
      card.append(name);
    }
    output.append(card);
  });
}

async function loadRoster() {
  const key = player.value;
  player.disabled = true;
  data = null;
  list.replaceChildren();
  byId('count').textContent = search.value = '';
  output.textContent = 'Loading teams…';
  try {
    const response = await fetch('./' + key + '.json');
    if (!response.ok) throw new Error(response.statusText);
    data = await response.json();
    boxes = data.names.map(name => {
      const label = document.createElement('label');
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = true;
      label.append(box, ' ' + name);
      list.append(label);
      return box;
    });
    render();
  } catch (error) {
    output.textContent = 'Could not load teams. Reload the page or choose another roster.';
    console.error(error);
  } finally {
    player.disabled = false;
  }
}

player.onchange = loadRoster;
kind.onchange = rooms.onchange = list.onchange = render;
search.oninput = () => {
  for (const label of list.children)
    label.hidden = !label.textContent.toLowerCase().includes(search.value.trim().toLowerCase());
};
for (const id of ['all','none']) byId(id).onclick = () => {
  if (!data) return;
  boxes.forEach(box => box.checked = id === 'all');
  render();
};
loadRoster();
