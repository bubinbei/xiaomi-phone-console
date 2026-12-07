const navigation = document.querySelector('#navigation');
const settings = document.querySelector('#settings');
const status = document.querySelector('#status');
const filter = document.querySelector('#filter');

const element = (tag, text) => {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  return node;
};

function renderSetting(setting) {
  const card = element('article');
  const row = element('div');
  row.className = 'controls';
  const result = element('output', 'Демо · по умолчанию');
  const hasOptions = Boolean(setting.options.length);
  const field = element(hasOptions ? 'select' : 'input');
  field.setAttribute('aria-label', setting.title);
  if (hasOptions) {
    field.append(new Option('Выбери значение', ''));
    for (const [value, label] of setting.options) field.append(new Option(label, value));
  } else {
    field.type = 'number';
    field.min = setting.low;
    field.max = setting.high;
    field.step = setting.decimal ? 'any' : '1';
    field.placeholder = `${setting.low}…${setting.high}`;
  }
  const apply = element('button', 'Применить');
  apply.dataset.action = 'apply';
  apply.addEventListener('click', () => {
    if (!field.value || !field.reportValidity()) {
      status.textContent = 'Выбери допустимое значение.';
      return;
    }
    const value = hasOptions ? field.selectedOptions[0].textContent : field.value;
    result.textContent = `Демо · ${value}`;
    status.textContent = `${setting.title} · ${value}`;
  });
  const undo = element('button', 'Вернуть');
  undo.addEventListener('click', () => {
    field.value = '';
    result.textContent = 'Демо · по умолчанию';
    status.textContent = `${setting.title} · исходное значение`;
  });
  row.append(result, field, apply, undo);
  card.append(element('h3', setting.title), element('p', setting.detail), row);
  return card;
}

try {
  const responses = await Promise.all(['theme.json', 'catalog.json'].map(path => fetch(path)));
  if (responses.some(response => !response.ok)) throw new Error('Не удалось загрузить каталог или палитру.');
  const [theme, catalog] = await Promise.all(responses.map(response => response.json()));
  for (const [name, color] of Object.entries(theme)) {
    if (/^#[0-9a-f]{6}$/i.test(color)) document.documentElement.style.setProperty(`--${name}`, color);
  }
  const cards = [];
  const groups = new Map();
  for (const setting of catalog) {
    if (!groups.has(setting.group)) {
      const section = element('section');
      const heading = element('h2', setting.group);
      heading.id = `group-${groups.size + 1}`;
      section.append(heading);
      settings.append(section);
      const link = element('a', setting.group);
      link.href = `#${heading.id}`;
      navigation.append(link);
      groups.set(setting.group, section);
    }
    const card = renderSetting(setting);
    groups.get(setting.group).append(card);
    cards.push({card, search: `${setting.title} ${setting.detail}`.toLocaleLowerCase('ru')});
  }
  filter.addEventListener('input', () => {
    const query = filter.value.trim().toLocaleLowerCase('ru');
    for (const {card, search} of cards) card.hidden = !search.includes(query);
    for (const section of groups.values()) section.hidden = !section.querySelector('article:not([hidden])');
  });
} catch (error) {
  status.textContent = `${error.message} Запусти локальный сервер по инструкции в README.`;
}
