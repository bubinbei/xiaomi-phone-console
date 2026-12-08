const navigation = document.querySelector('#navigation');
const settingsRoot = document.querySelector('#settings');
const statusText = document.querySelector('#status-text');
const filterInput = document.querySelector('#filter');
const changedCounter = document.querySelector('#changed-counter');
const filterPills = document.querySelectorAll('.pill');

// Демонстрационные «исходные значения на телефоне» для наглядного сравнения
const DEMO_DEFAULTS = {
  screen_brightness: '140',
  font_scale: '1.0',
  accelerometer_rotation: '1',
  user_rotation: '0',
  peak_refresh_rate: '60.0',
  time_12_24: '24',
  status_bar_show_battery_percent: '1',
  haptic_feedback_enabled: '1',
  sound_effects_enabled: '0',
  dtmf_tone: '1',
  vibrate_when_ringing: '1',
  charging_sounds_enabled: '1',
  charging_vibration_enabled: '1',
  lockscreen_sounds_enabled: '0',
  pointer_speed: '0',
  show_touches: '0',
  pointer_location: '0',
  long_press_timeout: '500'
};

let activeFilterMode = 'all';
const cardRegistry = [];

const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
};

const formatValue = (setting, raw) => {
  if (setting.options.length) {
    const found = setting.options.find(([v]) => String(v) === String(raw));
    return found ? found[1] : raw;
  }
  return String(raw);
};

function updateGlobalCounter() {
  const modifiedCount = cardRegistry.filter(item => item.getState() !== 'clean').length;
  changedCounter.textContent = `Изменено: ${modifiedCount}`;
  changedCounter.classList.toggle('has-changes', modifiedCount > 0);
}

function applyFilters() {
  const query = filterInput.value.trim().toLocaleLowerCase('ru');
  for (const item of cardRegistry) {
    const matchesText = item.search.includes(query);
    const matchesMode = activeFilterMode === 'all' || item.getState() !== 'clean';
    item.card.hidden = !(matchesText && matchesMode);
  }
  for (const section of settingsRoot.querySelectorAll('section')) {
    section.hidden = !section.querySelector('article:not([hidden])');
  }
}

function renderSetting(setting) {
  const initialVal = DEMO_DEFAULTS[setting.id] ?? (setting.options[0]?.[0] ?? String(setting.low));
  let appliedVal = initialVal;
  let draftVal = initialVal;
  let validDraft = true;

  const card = el('article', 'card');
  card.dataset.state = 'clean';

  // Header
  const head = el('div', 'card-head');
  const titleWrap = el('div');
  titleWrap.append(el('h3', '', setting.title), el('p', 'card-detail', setting.detail));
  const stateTag = el('span', 'state-tag', 'Демо');
  head.append(titleWrap, stateTag);

  // Comparison strip
  const compare = el('div', 'compare');
  const curSpan = el('span', 'val-current', `Было: ${formatValue(setting, initialVal)}`);
  const arrow = el('span', 'arrow', '→');
  const nextSpan = el('span', 'val-next', formatValue(setting, draftVal));
  compare.append(curSpan, arrow, nextSpan);

  // Control area
  const controlArea = el('div', 'control-area');
  let syncControlUI = () => { };

  if (setting.options.length) {
    const seg = el('div', 'segmented');
    seg.setAttribute('role', 'group');
    seg.setAttribute('aria-label', setting.title);
    const buttons = setting.options.map(([val, label]) => {
      const b = el('button', 'seg-btn', label);
      b.type = 'button';
      b.dataset.value = val;
      b.addEventListener('click', () => {
        draftVal = val;
        refreshState();
      });
      seg.append(b);
      return b;
    });
    syncControlUI = () => {
      for (const b of buttons) {
        b.setAttribute('aria-pressed', String(b.dataset.value === String(draftVal)));
      }
    };
    controlArea.append(seg);
  } else {
    const wrap = el('div', 'range-wrap');
    const range = el('input');
    range.type = 'range';
    range.min = setting.low;
    range.max = setting.high;
    range.step = setting.decimal ? '0.05' : '1';
    range.setAttribute('aria-label', `${setting.title} (ползунок)`);

    const num = el('input');
    num.type = 'number';
    num.min = setting.low;
    num.max = setting.high;
    num.step = setting.decimal ? '0.05' : '1';
    num.setAttribute('aria-label', `${setting.title} (значение)`);

    const onInput = (val) => {
      draftVal = val;
      validDraft = val !== '' && num.validity.valid;
      refreshState();
    };
    range.addEventListener('input', () => {
      num.value = range.value;
      onInput(range.value);
    });
    num.addEventListener('input', () => onInput(num.value));

    syncControlUI = () => {
      if (validDraft) range.value = draftVal;
      if (num.value !== draftVal) num.value = draftVal;
    };
    wrap.append(range, num);
    controlArea.append(wrap);
  }

  // Actions
  const actions = el('div', 'actions');
  const applyBtn = el('button', 'btn btn-apply', 'Применить');
  applyBtn.type = 'button';
  const undoBtn = el('button', 'btn btn-undo', 'Вернуть');
  undoBtn.type = 'button';

  applyBtn.addEventListener('click', () => {
    appliedVal = draftVal;
    refreshState();
    statusText.textContent = `Применено (демо): ${setting.title} → ${formatValue(setting, appliedVal)}`;
  });

  undoBtn.addEventListener('click', () => {
    draftVal = initialVal;
    appliedVal = initialVal;
    validDraft = true;
    refreshState();
    statusText.textContent = `Возвращено исходное значение: ${setting.title} → ${formatValue(setting, initialVal)}`;
  });

  actions.append(applyBtn, undoBtn);
  controlArea.append(actions);
  card.append(head, compare, controlArea);

  function refreshState() {
    let state = 'clean';
    if (String(draftVal) !== String(appliedVal)) {
      state = 'draft';
    } else if (String(appliedVal) !== String(initialVal)) {
      state = 'applied';
    }
    card.dataset.state = state;
    stateTag.textContent = state === 'draft' ? 'Пробное' : state === 'applied' ? 'Применено' : 'Демо';
    nextSpan.textContent = validDraft ? formatValue(setting, draftVal) : 'Недопустимое значение';
    applyBtn.disabled = !validDraft || String(draftVal) === String(appliedVal);
    undoBtn.disabled = state === 'clean';
    syncControlUI();
    updateGlobalCounter();
    if (activeFilterMode === 'modified') applyFilters();
  }

  refreshState();
  return {
    card,
    search: `${setting.title} ${setting.detail} ${setting.group}`.toLocaleLowerCase('ru'),
    getState: () => card.dataset.state
  };
}

try {
  const responses = await Promise.all(['theme.json', 'catalog.json'].map(path => fetch(path)));
  if (responses.some(r => !r.ok)) throw new Error('Не удалось загрузить каталог или палитру.');
  const [theme, catalog] = await Promise.all(responses.map(r => r.json()));

  for (const [name, color] of Object.entries(theme)) {
    if (/^#[0-9a-f]{6}$/i.test(color)) {
      document.documentElement.style.setProperty(`--${name}`, color);
    }
  }

  const groups = new Map();
  for (const setting of catalog) {
    if (!groups.has(setting.group)) {
      const section = el('section');
      const heading = el('h2', '', setting.group);
      heading.id = `group-${groups.size + 1}`;
      const grid = el('div', 'card-grid');
      section.append(heading, grid);
      settingsRoot.append(section);
      groups.set(setting.group, { section, grid, count: 0, headingId: heading.id });
    }
    const groupObj = groups.get(setting.group);
    const item = renderSetting(setting);
    groupObj.grid.append(item.card);
    groupObj.count += 1;
    cardRegistry.push(item);
  }

  for (const [name, info] of groups.entries()) {
    const link = el('a');
    link.href = `#${info.headingId}`;
    link.append(el('span', '', name), el('span', 'count', String(info.count)));
    navigation.append(link);
  }

  filterInput.addEventListener('input', applyFilters);
  filterPills.forEach(pill => {
    pill.addEventListener('click', () => {
      filterPills.forEach(p => {
        p.classList.remove('is-active');
        p.setAttribute('aria-pressed', 'false');
      });
      pill.classList.add('is-active');
      pill.setAttribute('aria-pressed', 'true');
      activeFilterMode = pill.dataset.filter;
      applyFilters();
    });
  });

  // Клавиатурный шорткат '/' для быстрого поиска
  window.addEventListener('keydown', (e) => {
    if (e.key === '/' && !document.activeElement?.matches('input, textarea, [contenteditable]')) {
      e.preventDefault();
      filterInput.focus();
    } else if (e.key === 'Escape' && document.activeElement === filterInput) {
      filterInput.value = '';
      applyFilters();
      filterInput.blur();
    }
  });
} catch (error) {
  statusText.textContent = `${error.message} Запусти локальный сервер по инструкции в README.`;
}
