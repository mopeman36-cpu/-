// ─── State ──────────────────────────────────────────────────────────────────

const MODE = { IDLE: 'idle', WORK: 'work', SHORT_BREAK: 'shortBreak', LONG_BREAK: 'longBreak' };

const state = {
  mode: MODE.IDLE,
  timeRemaining: 0,
  totalTime: 0,
  isPaused: false,
  timerRunning: false,
  timerInterval: null,
  sessionCount: 0,      // pomodoros in current long-break cycle
  totalCompleted: 0,    // today's total

  config: {
    workDuration: 25 * 60,
    shortBreak: 5 * 60,
    longBreak: 15 * 60,
    longBreakInterval: 4,
    autoStartBreak: false,
    autoStartWork: false,
    soundEnabled: true,
    alwaysOnTop: false,
  },

  tasks: [],
  stats: {},
};

// ─── DOM refs ───────────────────────────────────────────────────────────────

const $ = (id) => document.getElementById(id);

const dom = {
  timerDisplay: $('timer-display'),
  statusText: $('status-text'),
  progressRing: $('progress-ring'),
  sessionInfo: $('session-info'),
  btnMain: $('btn-main'),
  btnReset: $('btn-reset'),
  btnAot: $('btn-aot'),

  // Todo
  taskInput: $('task-input'),
  todoList: $('todo-list'),
  todoCount: $('todo-count'),
  btnAddTask: $('btn-add-task'),

  // Modals
  settingsModal: $('settings-modal'),
  statsModal: $('stats-modal'),
  notifOverlay: $('notif-overlay'),
  notifTitle: $('notif-title'),
  notifBody: $('notif-body'),

  // Settings fields
  setWork: $('set-work'),
  setShortBreak: $('set-short-break'),
  setLongBreak: $('set-long-break'),
  setInterval: $('set-interval'),
  setAutoBreak: $('set-auto-break'),
  setAutoWork: $('set-auto-work'),
  setSound: $('set-sound'),

  // Stats fields
  statToday: $('stat-today'),
  statTotal: $('stat-total'),
  statStatus: $('stat-status'),
};

const CIRCUMFERENCE = 2 * Math.PI * 85; // ~534.07

// ─── Electron API proxy ─────────────────────────────────────────────────────

const api = window.electronAPI || null;

// ─── Timer helpers ──────────────────────────────────────────────────────────

function stopTimerInterval() {
  if (state.timerInterval) {
    clearInterval(state.timerInterval);
    state.timerInterval = null;
  }
}

function startTimerInterval() {
  stopTimerInterval();
  state.timerInterval = setInterval(tick, 1000);
}

function setIdle() {
  state.mode = MODE.IDLE;
  updateDisplay();
  dom.btnMain.textContent = '开始';
}

// ─── Timer Logic ────────────────────────────────────────────────────────────

function getDuration() {
  switch (state.mode) {
    case MODE.WORK: return state.config.workDuration;
    case MODE.SHORT_BREAK: return state.config.shortBreak;
    case MODE.LONG_BREAK: return state.config.longBreak;
    default: return 0;
  }
}

function getColor() {
  switch (state.mode) {
    case MODE.WORK: return '#f38ba8';
    case MODE.LONG_BREAK: return '#89b4fa';
    case MODE.SHORT_BREAK: return '#a6e3a1';
    default: return '#f38ba8';
  }
}

function getStatusText() {
  if (state.mode === MODE.IDLE) return '点击开始';
  if (state.isPaused) return '已暂停';
  switch (state.mode) {
    case MODE.WORK: return '工作中';
    case MODE.SHORT_BREAK: return '休息中';
    case MODE.LONG_BREAK: return '长休息中';
  }
}

function formatTime(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}

function updateDisplay() {
  const display = state.mode === MODE.IDLE ? formatTime(state.config.workDuration) : formatTime(state.timeRemaining);
  dom.timerDisplay.textContent = display;
  dom.statusText.textContent = getStatusText();

  const color = getColor();
  let progress = 0;
  if (state.mode !== MODE.IDLE && state.totalTime > 0) {
    progress = 1 - (Math.max(0, state.timeRemaining) / state.totalTime);
  }
  dom.progressRing.style.strokeDashoffset = CIRCUMFERENCE * (1 - progress);
  dom.progressRing.style.stroke = color;
  dom.statusText.style.color = state.mode !== MODE.IDLE ? color : 'var(--subtext)';
}

function updateSessionInfo() {
  dom.sessionInfo.textContent = `今日已完成 ${state.totalCompleted} 个番茄`;
}

function tick() {
  if (!state.timerRunning || state.isPaused) return;

  state.timeRemaining--;

  if (state.timeRemaining <= 0) {
    timerComplete();
    return;
  }

  updateDisplay();
}

function startTimer() {
  if (state.timerRunning) return;
  state.timerRunning = true;
  state.isPaused = false;
  updateDisplay();
  dom.btnMain.textContent = '暂停';
  startTimerInterval();
}

function pauseTimer() {
  state.isPaused = true;
  stopTimerInterval();
  updateDisplay();
  dom.btnMain.textContent = '继续';
}

function resumeTimer() {
  state.isPaused = false;
  dom.btnMain.textContent = '暂停';
  startTimerInterval();
}

function resetTimer() {
  stopTimerInterval();
  state.timerRunning = false;
  state.isPaused = false;
  state.timeRemaining = 0;
  state.totalTime = 0;
  setIdle();
}

function startWork() {
  state.mode = MODE.WORK;
  state.timeRemaining = state.config.workDuration;
  state.totalTime = state.timeRemaining;
  startTimer();
}

function startBreak() {
  if (state.sessionCount >= state.config.longBreakInterval) {
    state.mode = MODE.LONG_BREAK;
    state.sessionCount = 0;
  } else {
    state.mode = MODE.SHORT_BREAK;
  }
  state.timeRemaining = getDuration();
  state.totalTime = state.timeRemaining;
  startTimer();
}

function timerComplete() {
  state.timerRunning = false;
  stopTimerInterval();
  if (state.config.soundEnabled) playSound();

  if (state.mode === MODE.WORK) {
    state.totalCompleted++;
    state.sessionCount++;
    saveStats();
    updateSessionInfo();
    showNotification('番茄完成！ 🎉', `已完成 ${state.totalCompleted} 个番茄`);
    if (state.config.autoStartBreak) {
      setTimeout(() => startBreak(), 500);
    } else {
      setIdle();
    }
  } else {
    showNotification('休息结束', '该继续工作了！ 💪');
    if (state.config.autoStartWork) {
      setTimeout(() => startWork(), 500);
    } else {
      setIdle();
    }
  }
  updateStatsDisplay();
}

// ─── Sound ──────────────────────────────────────────────────────────────────

function playSound() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const playNote = (freq, startTime, duration) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.frequency.value = freq;
      osc.type = 'sine';
      gain.gain.setValueAtTime(0.3, startTime);
      gain.gain.exponentialRampToValueAtTime(0.01, startTime + duration);
      osc.start(startTime);
      osc.stop(startTime + duration);
    };

    const t = ctx.currentTime;
    playNote(880, t, 0.15);
    playNote(1100, t + 0.2, 0.15);
    playNote(1320, t + 0.4, 0.3);
  } catch (e) { /* audio not available */ }
}

// ─── Notification ───────────────────────────────────────────────────────────

function showNotification(title, body) {
  if (api) api.showNotification(title, body);
  dom.notifTitle.textContent = title;
  dom.notifBody.textContent = body;
  dom.notifTitle.style.color = state.mode === MODE.WORK ? 'var(--break)' : 'var(--work)';
  dom.notifOverlay.classList.add('active');
}

function closeNotification() {
  dom.notifOverlay.classList.remove('active');
}

// ─── Main Button Handler ────────────────────────────────────────────────────

function toggleTimer() {
  if (state.mode === MODE.IDLE) { startWork(); return; }
  state.isPaused ? resumeTimer() : pauseTimer();
}

// ─── Todo ───────────────────────────────────────────────────────────────────

function addTask() {
  const text = dom.taskInput.value.trim();
  if (!text) return;

  state.tasks.push({ text, done: false, createdAt: Date.now() });
  dom.taskInput.value = '';
  saveTasks();
  renderTasks();
}

function toggleTask(index) {
  state.tasks[index].done = !state.tasks[index].done;
  saveTasks();
  renderTasks();
}

function deleteTask(index) {
  state.tasks.splice(index, 1);
  saveTasks();
  renderTasks();
}

function renderTasks() {
  dom.todoList.innerHTML = '';

  if (state.tasks.length === 0) {
    dom.todoList.innerHTML = '<div class="todo-empty">还没有待办事项<br>输入任务后点击添加</div>';
    dom.todoCount.textContent = '0/0';
    return;
  }

  const done = state.tasks.filter(t => t.done).length;
  dom.todoCount.textContent = `${done}/${state.tasks.length}`;

  state.tasks.forEach((task, i) => {
    const item = document.createElement('div');
    item.className = 'todo-item';

    const checkbox = document.createElement('div');
    checkbox.className = 'todo-checkbox' + (task.done ? ' done' : '');
    checkbox.textContent = '✓';
    checkbox.addEventListener('click', () => toggleTask(i));

    const text = document.createElement('div');
    text.className = 'todo-text' + (task.done ? ' done' : '');
    text.textContent = task.text;
    text.addEventListener('click', () => toggleTask(i));

    const del = document.createElement('button');
    del.className = 'todo-delete';
    del.textContent = '✕';
    del.addEventListener('click', () => deleteTask(i));

    item.appendChild(checkbox);
    item.appendChild(text);
    item.appendChild(del);
    dom.todoList.appendChild(item);
  });
}

// ─── Settings ───────────────────────────────────────────────────────────────

function openSettings() {
  dom.setWork.value = state.config.workDuration / 60;
  dom.setShortBreak.value = state.config.shortBreak / 60;
  dom.setLongBreak.value = state.config.longBreak / 60;
  dom.setInterval.value = state.config.longBreakInterval;
  dom.setAutoBreak.checked = state.config.autoStartBreak;
  dom.setAutoWork.checked = state.config.autoStartWork;
  dom.setSound.checked = state.config.soundEnabled;
  dom.settingsModal.classList.add('active');
}

function saveSettings() {
  const work = parseInt(dom.setWork.value) || 25;
  const shortB = parseInt(dom.setShortBreak.value) || 5;
  const longB = parseInt(dom.setLongBreak.value) || 15;
  const interval = parseInt(dom.setInterval.value) || 4;

  if (work < 1 || work > 120 || shortB < 1 || shortB > 120 || longB < 1 || longB > 120 || interval < 1 || interval > 20) {
    return;
  }

  state.config.workDuration = work * 60;
  state.config.shortBreak = shortB * 60;
  state.config.longBreak = longB * 60;
  state.config.longBreakInterval = interval;
  state.config.autoStartBreak = dom.setAutoBreak.checked;
  state.config.autoStartWork = dom.setAutoWork.checked;
  state.config.soundEnabled = dom.setSound.checked;

  saveConfig();
  dom.settingsModal.classList.remove('active');

  if (state.mode === MODE.IDLE) {
    updateDisplay();
  }
}

function closeSettings() {
  dom.settingsModal.classList.remove('active');
}

// ─── Stats ──────────────────────────────────────────────────────────────────

function openStats() {
  updateStatsDisplay();
  dom.statsModal.classList.add('active');
}

function updateStatsDisplay() {
  const today = new Date().toISOString().split('T')[0];
  const todayCount = state.stats[today] || 0;
  const total = Object.values(state.stats).reduce((a, b) => a + b, 0);
  dom.statToday.textContent = `${todayCount} 个番茄`;
  dom.statTotal.textContent = `${total} 个番茄`;

  const m = state.mode;
  dom.statStatus.textContent = m === MODE.WORK ? '工作中'
    : m === MODE.SHORT_BREAK || m === MODE.LONG_BREAK ? '休息中'
    : '闲置';
}

function resetStats() {
  if (confirm('确定要重置所有统计数据吗？')) {
    state.stats = {};
    state.totalCompleted = 0;
    saveStats();
    updateStatsDisplay();
    updateSessionInfo();
    dom.statsModal.classList.remove('active');
  }
}

function closeStats() {
  dom.statsModal.classList.remove('active');
}

// ─── Always on Top ──────────────────────────────────────────────────────────

function toggleAot() {
  state.config.alwaysOnTop = !state.config.alwaysOnTop;
  dom.btnAot.classList.toggle('active', state.config.alwaysOnTop);
  if (api) api.toggleAlwaysOnTop(state.config.alwaysOnTop);
  saveConfig();
}

// ─── Persistence ────────────────────────────────────────────────────────────

function saveConfig() { if (api) api.saveConfig(state.config); }
function saveStats() {
  state.stats[new Date().toISOString().split('T')[0]] = state.totalCompleted;
  if (api) api.saveStats(state.stats);
}
function saveTasks() { if (api) api.saveTasks(state.tasks); }

// ─── Data Loading ───────────────────────────────────────────────────────────

function loadFromAPI() {
  if (!api) return;

  api.onConfigLoaded((config) => {
    Object.assign(state.config, config);
    dom.btnAot.classList.toggle('active', state.config.alwaysOnTop);
    updateDisplay();
    updateSessionInfo();
  });

  api.onStatsLoaded((stats) => {
    state.stats = stats;
    state.totalCompleted = stats[new Date().toISOString().split('T')[0]] || 0;
    updateSessionInfo();
  });

  api.onTasksLoaded((tasks) => {
    state.tasks = tasks;
    renderTasks();
  });
}

// ─── Init ───────────────────────────────────────────────────────────────────

function init() {
  // Set up progress ring
  dom.progressRing.style.strokeDasharray = CIRCUMFERENCE;
  dom.progressRing.style.strokeDashoffset = CIRCUMFERENCE;

  // Load data from main process
  loadFromAPI();

  // --- Timer controls ---
  dom.btnMain.addEventListener('click', toggleTimer);
  dom.btnReset.addEventListener('click', resetTimer);

  // --- Keyboard shortcuts ---
  document.addEventListener('keydown', (e) => {
    if (e.target.tagName === 'INPUT') return; // don't capture when typing
    switch (e.key) {
      case ' ': e.preventDefault(); toggleTimer(); break;
      case 'r': case 'R': resetTimer(); break;
    }
  });

  // --- Todo ---
  dom.btnAddTask.addEventListener('click', addTask);
  dom.taskInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') addTask();
  });

  // --- Modals ---
  $('btn-settings').addEventListener('click', openSettings);
  $('btn-save-settings').addEventListener('click', saveSettings);
  $('btn-cancel-settings').addEventListener('click', closeSettings);

  $('btn-stats').addEventListener('click', openStats);
  $('btn-reset-stats').addEventListener('click', resetStats);
  $('btn-close-stats').addEventListener('click', closeStats);

  dom.btnAot.addEventListener('click', toggleAot);

  // --- Notification ---
  $('btn-notif-ok').addEventListener('click', () => {
    closeNotification();
    if (state.mode === MODE.IDLE && state.config.autoStartWork) {
      setTimeout(() => startWork(), 300);
    }
  });

  // --- Window controls ---
  const hide = () => api?.minimizeWindow();
  $('btn-minimize').addEventListener('click', hide);
  $('btn-close').addEventListener('click', hide);
  $('btn-hide').addEventListener('click', hide);

  // Close modals on overlay click
  document.querySelectorAll('.modal-overlay').forEach(el => {
    el.addEventListener('click', (e) => {
      if (e.target === el) {
        el.classList.remove('active');
      }
    });
  });
}

// Wait for DOM
document.addEventListener('DOMContentLoaded', init);
