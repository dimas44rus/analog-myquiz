import { useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  BookOpen,
  Check,
  CheckCircle2,
  CircleAlert,
  Clock3,
  Copy,
  Gamepad2,
  LoaderCircle,
  MonitorPlay,
  Plus,
  Play,
  Radio,
  RotateCcw,
  Send,
  Smartphone,
  Trash2,
  Trophy,
  Users,
  Wifi,
  XCircle,
  Zap,
} from 'lucide-react';

const API_URL = (import.meta.env.VITE_API_URL || window.location.origin).replace(/\/+$/, '');
const WS_URL = API_URL.replace(/^http/, 'ws');
const GUEST_KEY = 'myquiz_guest_quizzes_v1';
const readGuestQuizzes = () => { try { const data = JSON.parse(localStorage.getItem(GUEST_KEY) || '[]'); return Array.isArray(data) ? data : []; } catch { return []; } };
const authHeaders = () => ({ Authorization: `Bearer ${localStorage.getItem('quiz_token') || ''}` });

function useCountdown(deadline) {
  const [remaining, setRemaining] = useState(null);

  useEffect(() => {
    if (!deadline) {
      setRemaining(null);
      return undefined;
    }
    const tick = () => setRemaining(Math.max(0, Math.ceil((new Date(deadline).getTime() - Date.now()) / 1000)));
    tick();
    const interval = window.setInterval(tick, 250);
    return () => window.clearInterval(interval);
  }, [deadline]);

  return remaining;
}

function App() {
  const [user, setUser] = useState(null);
  const [guest, setGuest] = useState(false);
  const [showAuth, setShowAuth] = useState(false);
  const [authLoading, setAuthLoading] = useState(Boolean(localStorage.getItem('quiz_token')));
  useEffect(() => {
    if (!localStorage.getItem('quiz_token')) return;
    fetch(`${API_URL}/api/auth/me`, { headers: authHeaders() }).then((response) => {
      if (!response.ok) throw new Error('Сессия истекла');
      return response.json();
    }).then(setUser).catch(() => localStorage.removeItem('quiz_token')).finally(() => setAuthLoading(false));
  }, []);
  const logout = async () => {
    try { await fetch(`${API_URL}/api/auth/logout`, { method: 'POST', headers: authHeaders() }); } finally {
      localStorage.removeItem('quiz_token'); setUser(null); reset();
    }
  };
  const [mode, setMode] = useState('player');
  const [home, setHome] = useState(true);
  const [tab, setTab] = useState('ready');
  const [joinPin, setJoinPin] = useState('');
  const [session, setSession] = useState(null);
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const socketRef = useRef(null);

  const connect = ({ sessionId, role, token, playerId }) => {
    if (role === 'HOST') setMode('host');
    socketRef.current?.close();
    const socket = new WebSocket(`${WS_URL}/api/v1/ws/sessions/${sessionId}`);
    socketRef.current = socket;
    window.__quizSocket = socket;
    socket.onopen = () => {
      socket.send(JSON.stringify({
        event: 'connection.authenticate',
        payload: {
          protocol_version: 1,
          role,
          access_token: role === 'HOST' ? token : null,
          jwt_token: role === 'HOST' ? localStorage.getItem('quiz_token') : null,
          reconnect_token: role === 'PLAYER' ? token : null,
          last_sequence: 0,
        },
      }));
    };
    socket.onmessage = (message) => {
      const frame = JSON.parse(message.data);
      if (frame.event === 'session.snapshot') setSnapshot(frame.payload);
      if (frame.event === 'connection.accepted') setNotice('Соединение установлено');
      if (frame.event === 'error') setError(frame.payload?.message || 'Ошибка соединения');
      if (frame.event === 'question.intro.started' || frame.event === 'question.active.started') {
        setSnapshot((current) => ({ ...current, state: frame.event === 'question.intro.started' ? 'QUESTION_INTRO' : 'QUESTION_ACTIVE', ...frame.payload, current_question: frame.payload.question }));
      }
      if (frame.event === 'game.state.changed') setSnapshot((current) => ({ ...current, state: frame.payload.to, deadline_at: frame.payload.deadline_at, state_version: frame.state_version }));
      if (frame.event === 'answer.reveal.started') setSnapshot((current) => ({ ...current, state: 'ANSWER_REVEAL', ...frame.payload }));
      if (frame.event === 'leaderboard.updated') setSnapshot((current) => ({ ...current, state: 'LEADERBOARD', ...frame.payload }));
      if (frame.event === 'game.finished') setSnapshot((current) => ({ ...current, state: 'FINISHED', ...frame.payload }));
      if (frame.event === 'lobby.player.joined') setSnapshot((current) => ({ ...current, players_count: frame.payload.players_count, players: [...(current?.players || []), frame.payload.player] }));
      if (frame.event === 'player.answer.accepted') setNotice('Ответ принят');
    };
    socket.onerror = () => setError('Не удалось подключиться к игровому серверу');
    socket.onclose = () => setNotice('Соединение закрыто');
  };

  useEffect(() => () => socketRef.current?.close(), []);

  const send = (event, payload = {}) => {
    if (socketRef.current?.readyState !== WebSocket.OPEN) {
      setError('Соединение с игрой ещё не установлено');
      return;
    }
    socketRef.current.send(JSON.stringify({ event, payload }));
  };

  const reset = () => {
    socketRef.current?.close();
    socketRef.current = null;
    setSession(null);
    setSnapshot(null);
    setError('');
    setNotice('');
  };

  const navigate = (nextTab) => { setShowAuth(false); reset(); setTab(nextTab); setMode(['history', 'ready'].includes(nextTab) ? 'player' : 'host'); setHome(false); };
  const navigation = <nav className="top-navigation" aria-label="Разделы викторин" style={{ '--active-tab': ['ready', 'mine', 'history', 'builder'].indexOf(tab) }} data-active={!home && tab !== 'join'}><span className="nav-indicator" aria-hidden="true" />{[['ready', 'Готовые игры'], ['mine', 'Мои игры'], ['history', 'История игр'], ['builder', 'Конструктор']].map(([key, label]) => <button key={key} className={!home && tab === key ? 'library-tab active' : 'library-tab'} onClick={() => navigate(key)}>{label}</button>)}</nav>;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand"><span className="brand-mark"><Zap size={17} /></span><span>МайКвиз</span></div>
        <button className="ghost-button" onClick={() => { reset(); setHome(true); }}>На главную</button>
        {navigation}

        {user ? <button className="account-button" onClick={logout}>{user.username} · Выйти</button> : <button className="account-button" onClick={() => { reset(); setHome(false); setShowAuth(true); }}>Войти / Профиль</button>}
        {session && <button className="ghost-button" onClick={reset} title="Выйти из текущей комнаты"><RotateCcw size={16} /> Новая комната</button>}
      </header>

      {home ? <main className="home-main"><div className="home-content"><div className="home-heading"><span className="home-index">01 / Вход в игру</span><h1>Игра уже началась?</h1><p>Введите шестизначный код с экрана ведущего</p></div><form onSubmit={(event) => { event.preventDefault(); setMode('player'); setGuest(true); setHome(false); }}><label htmlFor="landing-pin">Код игры</label><div className="pin-entry"><div className="pin-cells" aria-hidden="true">{Array.from({ length: 6 }, (_, index) => <span key={index} className={joinPin[index] ? 'filled' : ''}>{joinPin[index] || '·'}</span>)}</div><input id="landing-pin" inputMode="numeric" autoComplete="one-time-code" maxLength="6" value={joinPin} onChange={(event) => setJoinPin(event.target.value.replace(/\D/g, ''))} /></div><button className="primary-button" disabled={joinPin.length !== 6}>Подключиться</button></form></div></main> : <main className="main-grid">
        <section className="intro-panel">
          <h1>Викторина начинается здесь</h1>
          <p>Выберите готовую игру или создайте свою. Участники подключатся по коду.</p>
          <div className="mode-switch" role="tablist" aria-label="Режим приложения" data-mode={mode}><span className="mode-indicator" aria-hidden="true" />
            <button className={mode === 'host' ? 'mode-button active' : 'mode-button'} onClick={() => { setMode('host'); setTab(user ? 'ready' : 'mine'); setShowAuth(false); reset(); }}><MonitorPlay size={17} /> Ведущий</button>
            <button className={mode === 'player' ? 'mode-button active' : 'mode-button'} onClick={() => { setMode('player'); setTab('join'); setShowAuth(false); reset(); }}><Smartphone size={17} /> Игрок</button>
          </div>
          <div className="signal-list">
            <div><Wifi size={16} /><span>Состояние игры синхронизировано</span></div>
            <div><ShieldIcon /><span>Ответы раскрываются только после раунда</span></div>
          </div>
        </section>

        <section className="workspace-panel">
          {error && <div className="alert error"><CircleAlert size={18} /> {error}</div>}
          {notice && !error && <div className="alert notice"><CheckCircle2 size={18} /> {notice}</div>}
          {authLoading ? <p>Загрузка аккаунта...</p> : showAuth ? <AuthForm onLogin={(account) => { setUser(account); setShowAuth(false); }} /> : mode === 'host' && !user && ['mine', 'builder'].includes(tab) ? <div className="access-screen"><span className="access-index">Кабинет ведущего / 01</span><h2>Создавайте игры для своей компании</h2><p>Войдите, чтобы создавать квизы, запускать комнаты и смотреть результаты завершённых игр</p><ul><li>Свои вопросы и готовые викторины</li><li>Комнаты с кодом для участников</li><li>История игр и результаты победителей</li></ul><AuthForm onLogin={(account) => setUser(account)} host /></div> : mode === 'player' && tab === 'history' ? <PlayerHistory user={user} onLogin={() => setShowAuth(true)} /> : (mode === 'host' || tab === 'ready') ? <HostView onHostLogin={() => { setMode('host'); setTab('mine'); }} session={session} snapshot={snapshot} setSession={setSession} connect={connect} send={send} tab={tab} setTab={setTab} user={user} /> : <><div className="guest-badge" hidden={Boolean(user)}><span className="status-dot" /> Вы в режиме гостя</div><PlayerView session={session} snapshot={snapshot} setSession={setSession} connect={connect} user={user} initialPin={joinPin} onLogin={() => setShowAuth(true)} onCreate={() => navigate('builder')} /></>}

        </section>
      </main>}
      <footer className="footer"><span>МайКвиз / Игры для компании</span><span>Создавайте вопросы. Играйте вместе.</span></footer>
    </div>
  );
}

function AuthForm({ onLogin, host = false }) {
  const [register, setRegister] = useState(false);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const submit = async (event) => {
    event.preventDefault(); setError(''); setLoading(true);
    try {
      const response = await fetch(`${API_URL}/api/auth/${register ? 'register' : 'login'}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }) });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Проверьте логин и пароль');
      localStorage.setItem('quiz_token', data.accessToken); onLogin(data.user);
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  };
  return <div className="form-view"><h2>{register ? 'Создать аккаунт' : host ? 'Вход для ведущего' : 'Вход в аккаунт'}</h2><p className="muted">{host ? 'Войдите или создайте аккаунт' : 'Сохраняйте свои квизы и историю игр'}</p>{error && <div className="inline-error" role="alert">{error}</div>}<form className="quiz-form" onSubmit={submit}><label>Логин<input value={username} onChange={(e) => setUsername(e.target.value)} minLength={3} maxLength={64} pattern="[a-zA-Z0-9_.-]+" required autoComplete="username" placeholder="Латинские буквы и цифры" /></label><label>Пароль<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={8} maxLength={128} required autoComplete={register ? 'new-password' : 'current-password'} /></label><button className="primary-button" disabled={loading}>{loading ? 'Подождите...' : register ? 'Зарегистрироваться' : 'Войти'}</button><button type="button" className="secondary-button" onClick={() => { setRegister(!register); setError(''); }}>{register ? 'Уже есть аккаунт? Войти' : 'Создать аккаунт'}</button></form></div>;
}

function HostView({ session, snapshot, setSession, connect, send, tab, setTab, user, onHostLogin }) {
  if (!session) return <QuizLibrary setSession={setSession} connect={connect} tab={tab} setTab={setTab} user={user} onHostLogin={onHostLogin} />;
  return <HostGame session={session} snapshot={snapshot} send={send} />;
}

function QuizLibrary({ setSession, connect, tab, setTab, user, onHostLogin }) {
  const [quizzes, setQuizzes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [pendingDelete, setPendingDelete] = useState(null);
  const [removingId, setRemovingId] = useState(null);
  const [history, setHistory] = useState([]);
  const [localQuizzes, setLocalQuizzes] = useState(readGuestQuizzes);
  const [editing, setEditing] = useState(null);
  const [preview, setPreview] = useState(null);

  const loadQuizzes = async () => {
    setLoading(true);
    try {
      const response = await fetch(`${API_URL}/api/quizzes${user ? '' : '/demo'}`, { headers: user ? authHeaders() : {} });
      if (!response.ok) throw new Error('Не удалось загрузить библиотеку квизов');
      setQuizzes(await response.json());
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadQuizzes(); }, [user]);
  useEffect(() => {
    if (tab !== 'history' || !user) return;
    fetch(`${API_URL}/api/auth/history`, { headers: authHeaders() }).then((response) => {
      if (!response.ok) throw new Error('Не удалось загрузить историю');
      return response.json();
    }).then(setHistory).catch((err) => setError(err.message));
  }, [tab]);

  const deleteQuiz = async () => {
    if (!pendingDelete) return;
    const quizId = pendingDelete.id;
    if (pendingDelete.local) { const next = localQuizzes.filter((q) => q.id !== quizId); try { localStorage.setItem(GUEST_KEY, JSON.stringify(next)); setLocalQuizzes(next); setPendingDelete(null); } catch { setError('Не удалось сохранить изменения в браузере'); } return; }
    setRemovingId(quizId);
    try {
      const response = await fetch(`${API_URL}/api/quizzes/${quizId}`, { method: 'DELETE', headers: authHeaders() });
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail || 'Не удалось удалить квиз');
      window.setTimeout(() => { setQuizzes((current) => current.filter((quiz) => quiz.id !== quizId)); setRemovingId(null); setPendingDelete(null); }, 360);
    } catch (deleteError) {
      setRemovingId(null);
      setPendingDelete(null);
      setError(deleteError.message);
    }
  };

  const launch = async (quiz) => {
    if (!user) { onHostLogin(); return; }
    setError('');
    try {
      const endpoint = quiz.local ? '/api/rooms/guest' : user ? '/api/rooms' : `/api/rooms/guest/demo/${quiz.id}`;
      const response = await fetch(`${API_URL}${endpoint}`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...(user ? authHeaders() : {}) }, body: JSON.stringify(quiz.local ? quiz : { quiz_id: quiz.id }) });
      const data = await response.json();
      if (!response.ok) { setError(data.detail || 'Не удалось запустить комнату'); return; }
      setSession({ ...data, role: 'HOST' });
      connect({ sessionId: data.session_id, role: 'HOST', token: data.host_token });
    } catch (launchError) {
      setError(`Сервер недоступен: ${launchError.message}`);
    }
  };

  const showQuestions = async (quiz) => {
    try {
      if (quiz.local) { setPreview(quiz); return; }
      const response = await fetch(`${API_URL}/api/quizzes/demo/${quiz.id}/questions`);
      if (!response.ok) throw new Error('Не удалось загрузить вопросы');
      setPreview({ ...quiz, questions: await response.json() });
    } catch (err) { setError(err.message); }
  };
  const exportQuiz = (quiz) => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(quiz, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a'); link.href = url; link.download = 'myquiz.json'; link.click(); URL.revokeObjectURL(url);
  };
  const saveToAccount = async (quiz) => {
    try {
      const response = await fetch(`${API_URL}/api/quizzes`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeaders() }, body: JSON.stringify(quiz) });
      if (!response.ok) throw new Error('Не удалось сохранить в аккаунт');
      await loadQuizzes(); setError('Копия сохранена в аккаунт.');
    } catch (err) { setError(err.message); }
  };
  return <div className="library-view" key={tab}>
    <div className="section-kicker"><span>{user ? 'Кабинет ведущего' : 'Каталог игр'}</span></div>
    <div className="library-heading"><div><h2>{tab === 'builder' ? 'Конструктор квиза' : tab === 'history' ? 'История игр' : tab === 'mine' ? 'Мои игры' : 'Готовые игры'}</h2><p className="muted">{tab === 'builder' ? 'Соберите вопросы и подготовьте игру для участников.' : 'Запустите готовый квиз или соберите свой набор вопросов.'}</p></div><BookOpen size={32} className="library-heading-icon" /></div>
    {error && <div className="inline-error"><CircleAlert size={16} /> {error}</div>}
    {tab === 'builder' ? <QuizBuilder key={editing?.id || 'new'} initialQuiz={editing} onSaved={async (quiz) => { if (editing) { const next = [...localQuizzes.filter((item) => item.id !== quiz.id), quiz]; localStorage.setItem(GUEST_KEY, JSON.stringify(next)); setLocalQuizzes(next); } else { const response = await fetch(`${API_URL}/api/quizzes`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeaders() }, body: JSON.stringify(quiz) }); if (!response.ok) throw new Error('Не удалось сохранить квиз в аккаунт'); await loadQuizzes(); } setEditing(null); setTab('mine'); }} /> : tab === 'history' ? <div className="leaderboard">{history.length ? history.map((game) => <div className="leader-row" key={game.id}><span>{game.quiz_title}<br /><small>{new Date(game.played_at).toLocaleString('ru-RU')}</small></span><span>{game.players_count} игроков</span><span>{game.winner_name || '—'}</span></div>) : <p className="empty-state">Здесь появятся завершённые игры</p>}</div> : <div className="quiz-library">{loading ? <div className="loading-state"><LoaderCircle className="spin" size={20} /> Загружаем квизы...</div> : (tab === 'mine' && !loading && !localQuizzes.length && !quizzes.some((quiz) => !quiz.is_system)) ? <div className="empty-state"><strong>Пока нет своих игр</strong><p>Создайте первый квиз в конструкторе</p><button className="secondary-button" onClick={() => { setEditing(null); setTab('builder'); }}>Создать квиз</button></div> : (tab === 'ready' ? quizzes.filter((quiz) => quiz.is_system) : [...localQuizzes, ...quizzes.filter((quiz) => !quiz.is_system)]).map((quiz) => <QuizCard key={quiz.id} quiz={quiz} removing={removingId === quiz.id} onLaunch={launch} onDelete={() => setPendingDelete(quiz)} onPreview={() => showQuestions(quiz)} onEdit={() => { setEditing(quiz); setTab('builder'); }} onExport={() => exportQuiz(quiz)} onSaveAccount={() => saveToAccount(quiz)} user={user} />)}</div>}
    {preview && <div className="delete-dialog-backdrop"><div className="delete-dialog preview-dialog" role="dialog" aria-modal="true" aria-label="Вопросы квиза"><h3>{preview.title}</h3><ol>{preview.questions.map((q, i) => <li key={i}><strong>{q.text}</strong><p>{q.options.join(' · ')}</p></li>)}</ol><button className="secondary-button" onClick={() => setPreview(null)}>Закрыть</button></div></div>}
    {pendingDelete && <div className="delete-dialog-backdrop" role="presentation"><div className="delete-dialog" role="dialog" aria-modal="true"><strong>Удалить квиз?</strong><p>«{pendingDelete.title}» и все его вопросы будут удалены.</p><div><button className="secondary-button" onClick={() => setPendingDelete(null)}>Отмена</button><button className="danger-button" onClick={deleteQuiz}><Trash2 size={16} /> Удалить</button></div></div></div>}
  </div>;
}

function QuizCard({ quiz, onLaunch, onDelete, onPreview, onEdit, onExport, onSaveAccount, user, removing }) {
  return <article className={removing ? 'quiz-card removing' : 'quiz-card'}><div className="quiz-cover"><span className="cover-symbol"><BookOpen size={24} strokeWidth={1.5} /></span><small>{quiz.category}</small>{!quiz.is_system && <button className="delete-card-button" onClick={onDelete} title="Удалить квиз" aria-label={`Удалить квиз ${quiz.title}`}><Trash2 size={15} /></button>}</div><div className="quiz-card-body"><h3>{quiz.title}</h3><p>{quiz.description}</p><div className="quiz-card-footer"><span>{quiz.question_count ?? quiz.questions?.length} вопросов</span><button className="card-action" onClick={() => onLaunch(quiz)}><Play size={15} /> Запустить как ведущий</button></div><div className="quiz-card-links">{(quiz.is_system || quiz.local) && <button onClick={onPreview}>Посмотреть вопросы</button>}{quiz.local && <><button onClick={onEdit}>Редактировать</button><button onClick={onExport}>Экспорт</button>{user && <button onClick={onSaveAccount}>Сохранить в аккаунт</button>}</>}</div></div></article>;
}

function QuizBuilder({ onSaved, initialQuiz }) {
  const emptyQuestion = () => ({ question_type: 'choice', text: '', options: ['', '', '', ''], correct_option_index: 0, explanation: '', time_limit: 30, max_points: 1000 });
  const [title, setTitle] = useState(initialQuiz?.title || '');
  const [description, setDescription] = useState(initialQuiz?.description || '');
  const [category, setCategory] = useState(initialQuiz?.category || 'Мой квиз');
  const [questions, setQuestions] = useState(() => initialQuiz?.questions?.map((question) => ({ ...emptyQuestion(), ...question, max_points: question.max_points ?? 1000 })) || [emptyQuestion()]);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');
  const [attempted, setAttempted] = useState(false);

  const formReady = title.trim() && questions.every((question) => question.text.trim() && (question.question_type === 'text' ? question.options[0].trim() : question.options.every((option) => option.trim())));

  const updateQuestion = (questionIndex, field, value) => setQuestions((current) => current.map((question, index) => index === questionIndex ? { ...question, [field]: value } : question));
  const updateOption = (questionIndex, optionIndex, value) => setQuestions((current) => current.map((question, index) => index === questionIndex ? { ...question, options: question.options.map((option, itemIndex) => itemIndex === optionIndex ? value : option) } : question));
  const save = async (event) => {
    event.preventDefault();
    setAttempted(true);
    if (!formReady) {
      setError('Заполните название, текст вопроса и все 4 варианта ответа.');
      return;
    }
    if (questions.some((question) => !Number.isInteger(question.time_limit) || question.time_limit < 10 || question.time_limit > 60)) {
      setError('Время на каждый вопрос должно составлять от 10 до 60 секунд.');
      return;
    }
    if (questions.some((question) => !Number.isInteger(question.max_points) || question.max_points < 1 || question.max_points > 100000)) {
      setError('Максимум баллов за вопрос должен быть от 1 до 100000.');
      return;
    }
    setSaving(true);
    setSaved(false);
    setError('');
    try {
      await onSaved({ id: initialQuiz?.id || crypto.randomUUID(), local: true, is_system: false, title, description, category, questions, created_at: initialQuiz?.created_at || new Date().toISOString() });
      setSaved(true);
    } catch (saveError) {
      setError(`Не удалось сохранить: ${saveError.message}`);
    } finally {
      setSaving(false);
    }
  };

  return <form noValidate className="builder-form" onSubmit={save}><div className="builder-head"><div><h3>Новый квиз</h3><p className="muted">Добавьте вопросы, ответы и пояснения для игроков.</p></div><span className="question-total">{questions.length} {questions.length === 1 ? 'вопрос' : 'вопроса'}</span></div>{error && <div className="inline-error"><CircleAlert size={16} /> {error}</div>}<div className="builder-meta"><label>Название<input value={title} placeholder="Например, Квиз для команды" onChange={(event) => setTitle(event.target.value)} /></label><label>Категория<input value={category} onChange={(event) => setCategory(event.target.value)} /></label><label className="full-field">Описание<textarea value={description} placeholder="О чём этот квиз?" onChange={(event) => setDescription(event.target.value)} /></label></div>{questions.map((question, questionIndex) => <div className="builder-question" key={questionIndex}><div className="builder-question-top"><strong>Вопрос {questionIndex + 1}</strong>{questions.length > 1 && <button type="button" className="icon-button" onClick={() => setQuestions((current) => current.filter((_, index) => index !== questionIndex))} title="Удалить вопрос"><Trash2 size={16} /></button>}</div><input className={attempted && !question.text.trim() ? 'field-invalid' : ''} aria-invalid={attempted && !question.text.trim()} value={question.text} placeholder="Текст вопроса" onChange={(event) => updateQuestion(questionIndex, 'text', event.target.value)} /><label>Тип ответа<select className="question-type-select" value={question.question_type} onChange={(event) => { updateQuestion(questionIndex, 'question_type', event.target.value); updateQuestion(questionIndex, 'correct_option_index', 0); }}><option value="choice">Выбор варианта</option><option value="text">Текстовый ответ</option></select></label>{question.question_type === 'text' ? <label>Правильный ответ<input value={question.options[0]} onChange={(event) => updateOption(questionIndex, 0, event.target.value)} placeholder="Введите правильный ответ" /><small>Регистр букв и пробелы по краям не учитываются.</small></label> : <div className="builder-options">{question.options.map((option, optionIndex) => <div className="builder-option" key={optionIndex}><button type="button" className={question.correct_option_index === optionIndex ? 'correct-toggle selected' : 'correct-toggle'} onClick={() => updateQuestion(questionIndex, 'correct_option_index', optionIndex)} title="Отметить правильным">{question.correct_option_index === optionIndex ? <Check size={15} /> : String.fromCharCode(65 + optionIndex)}</button><input className={attempted && !option.trim() ? 'field-invalid' : ''} aria-invalid={attempted && !option.trim()} value={option} placeholder={`Вариант ${optionIndex + 1}`} onChange={(event) => updateOption(questionIndex, optionIndex, event.target.value)} /></div>)}</div>}<div className="builder-bottom"><input className="question-explanation" value={question.explanation} placeholder="Пояснение после ответа" onChange={(event) => updateQuestion(questionIndex, 'explanation', event.target.value)} /><label className="question-setting-field">Секунд<input type="number" min="10" max="60" value={question.time_limit} onChange={(event) => updateQuestion(questionIndex, 'time_limit', Number(event.target.value))} /></label><label className="question-setting-field">Максимум баллов<input type="number" min="1" max="100000" step="1" className={attempted && (!Number.isInteger(question.max_points) || question.max_points < 1 || question.max_points > 100000) ? 'field-invalid' : ''} aria-invalid={attempted && (!Number.isInteger(question.max_points) || question.max_points < 1 || question.max_points > 100000)} value={question.max_points} onChange={(event) => updateQuestion(questionIndex, 'max_points', Number(event.target.value))} /></label><small className="question-points-hint">Быстрый правильный ответ приносит больше баллов.</small></div></div>)}<div className="builder-actions"><button type="button" className="secondary-button" onClick={() => setQuestions((current) => [...current, emptyQuestion()])}><Plus size={17} /> Добавить вопрос</button><button className={saving ? 'primary-button saving' : saved ? 'primary-button saved' : 'primary-button'} disabled={saving}>{saving ? <LoaderCircle className="spin" size={18} /> : <Check size={18} />} {saving ? 'Сохраняем...' : saved ? 'Сохранено' : 'Сохранить квиз'}</button></div></form>;
}

function HostGame({ session, snapshot, send }) {
  const countdown = useCountdown(snapshot?.deadline_at);
  const state = snapshot?.state || 'LOBBY';
  const copyPin = () => navigator.clipboard?.writeText(session.pin_code);
  const canAdvance = state === 'ANSWER_REVEAL' || state === 'LEADERBOARD';
  return <div className="game-view">
    <div className="room-header"><div><div className="room-label">Код комнаты</div><button className="pin-code" onClick={copyPin} title="Скопировать PIN-код">{session.pin_code}<Copy size={18} /></button></div><div className="connection-badge"><span className="status-dot" /> В эфире</div></div>
    {state === 'LOBBY' && <div className="lobby-stage"><div className="lobby-icon"><Users size={30} /></div><h2>Комната готова</h2><p className="muted">Пусть игроки откроют сайт и введут PIN-код.</p><div className="player-count"><strong>{snapshot?.players_count || 0}</strong><span>игроков в лобби</span></div><div className="player-badges">{(snapshot?.players || []).map((player) => <span className="player-badge" key={player.player_id}><span className="status-dot" />{player.nickname}</span>)}</div><button className="primary-button wide" onClick={() => send('host.game.start', { expected_state_version: snapshot?.state_version || 0 })}><Play size={18} /> Начать игру</button></div>}
    {state === 'FINISHED' && <div className="final-stage"><Confetti /><div className="trophy-line"><Trophy size={27} /> Игра завершена</div><h2>Финальный пьедестал</h2><Leaderboard top={snapshot?.podium} /></div>}
    {state !== 'LOBBY' && state !== 'FINISHED' && <div className="question-stage" key={`${state}-${snapshot?.current_question?.id || 'round'}`}><div className="stage-meta"><span>Вопрос {snapshot?.question_position || 1} из {snapshot?.question_count || 1}</span><span className={countdown !== null && countdown <= 5 ? 'timer urgent' : 'timer'}><Clock3 size={16} /> {countdown ?? '--'} сек</span></div>{state === 'QUESTION_ACTIVE' && <div className={countdown !== null && countdown <= 5 ? 'timer-track danger' : 'timer-track'}><span style={{ width: `${Math.min(100, Math.max(0, (countdown / (snapshot?.current_question?.time_limit_seconds || 30)) * 100))}%` }} /></div>}{snapshot?.current_question && <><h2>{snapshot.current_question.prompt}</h2><div className="answers-grid">{snapshot.current_question.options.map((option) => <div className={snapshot.correct_option_ids?.includes(option.id) ? 'answer-card correct' : 'answer-card'} key={option.id}><span className="answer-letter">{String.fromCharCode(64 + option.position)}</span><span>{option.text}</span>{snapshot.correct_option_ids?.includes(option.id) && <CheckCircle2 size={18} />}</div>)}</div></>}{state === 'QUESTION_ACTIVE' && <div className="waiting-bar"><Radio size={17} /> Ответы принимаются <span>{snapshot?.players_count || 0} игроков</span></div>}{state === 'ANSWER_REVEAL' && <>{<div className="reveal-bar"><Trophy size={17} /> Правильный ответ раскрыт</div>}{snapshot.correct_text && <p>Правильный ответ: {snapshot.correct_text}</p>}{snapshot.explanation && <div className="explanation host-explanation">{snapshot.explanation}</div>}</>}{state === 'LEADERBOARD' && <Leaderboard top={snapshot?.top} />}{canAdvance && <button className="primary-button wide" onClick={() => send('host.game.advance', { expected_state_version: snapshot?.state_version })}><ArrowRight size={18} /> {state === 'LEADERBOARD' ? 'Следующий вопрос' : 'Показать рейтинг'}</button>}</div>}
  </div>;
}

function PlayerHistory({ user, onLogin }) {
  const [history, setHistory] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!user) return;
    fetch(`${API_URL}/api/auth/player-history`, { headers: authHeaders() }).then((response) => {
      if (!response.ok) throw new Error('Не удалось загрузить историю');
      return response.json();
    }).then(setHistory).catch((err) => setError(err.message));
  }, [user]);
  if (!user) return <div className="access-screen history-invite"><span className="access-index">История игрока / 01</span><h2>История ваших игр</h2><p>Войдите в аккаунт, чтобы сохранять историю игр и статистику</p><button className="primary-button" onClick={onLogin}>Войти в аккаунт <ArrowRight size={17} /></button></div>;
  return <div><h2>История ваших игр</h2>{error && <p className="inline-error">{error}</p>}<div className="leaderboard">{history.length ? history.map((game) => <div className="leader-row" key={game.session_id + game.nickname}><span>{game.quiz_title}<br /><small>{new Date(game.played_at).toLocaleString('ru-RU')} · {game.nickname}</small></span><span>Место: {game.rank}</span><strong>{game.score} очков</strong></div>) : <p className="empty-state">Здесь появятся завершённые игры</p>}</div></div>;
}

function PlayerView({ session, snapshot, setSession, connect, user, initialPin, onLogin, onCreate }) {
  const [history, setHistory] = useState(null);
  const [historyError, setHistoryError] = useState('');
  const showHistory = async () => {
    try {
      const response = await fetch(`${API_URL}/api/auth/player-history`, { headers: authHeaders() });
      if (!response.ok) throw new Error('Не удалось загрузить историю игр');
      setHistory(await response.json()); setHistoryError('');
    } catch (err) { setHistoryError(err.message); }
  };
  if (!session) return <><JoinRoom setSession={setSession} connect={connect} user={user} initialPin={initialPin} />{user ? <div className="builder-actions"><button className="secondary-button" onClick={showHistory}>История игр</button><button className="secondary-button" onClick={onCreate}>Создать квиз</button></div> : <div className="player-account-prompt"><span>Хотите сохранить историю игр?</span><button type="button" className="player-account-link" onClick={onLogin}>Войти в аккаунт →</button></div>}{historyError && <p className="inline-error" role="alert">{historyError}</p>}{history && <div className="leaderboard"><h3>История игр</h3>{history.length ? history.map((game) => <div className="leader-row" key={game.session_id + game.nickname}><span>{game.quiz_title}<br /><small>{new Date(game.played_at).toLocaleString('ru-RU')} · {game.nickname}</small></span><span>Место: {game.rank}</span><strong>{game.score} очков</strong></div>) : <p className="muted">Завершённых игр пока нет.</p>}</div>}</>;
  return <PlayerGame session={session} snapshot={snapshot} />;
}

function JoinRoom({ setSession, connect, user, initialPin }) {
  const [pin, setPin] = useState(initialPin || '');
  const [nickname, setNickname] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const join = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');
    try {
      const response = await fetch(`${API_URL}/api/v1/sessions/join`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...(user ? authHeaders() : {}) }, body: JSON.stringify({ pin_code: pin, nickname }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail?.message || data.detail || 'Не удалось войти в комнату');
      setSession({ ...data, role: 'PLAYER' });
      connect({ sessionId: data.session_id, role: 'PLAYER', token: data.reconnect_token, playerId: data.player_id });
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  };
  return <div className="form-view player-form"><div className="section-kicker"><span className="kicker-icon player"><Smartphone size={18} /></span><span>Режим игрока</span></div><h2>Войдите в игру</h2><p className="muted">Введите код комнаты с экрана ведущего.</p>{error && <div className="inline-error" role="alert">{error}</div>}<form onSubmit={join} className="quiz-form"><label>PIN-код<input className="pin-input" inputMode="numeric" maxLength="6" placeholder="000000" value={pin} onChange={(event) => setPin(event.target.value.replace(/\D/g, ''))} /></label><label>Ваш никнейм<input maxLength="32" placeholder="Например, Даша" value={nickname} onChange={(event) => setNickname(event.target.value)} /></label><button className="primary-button" disabled={loading || pin.length !== 6 || nickname.trim().length < 2}>{loading ? <LoaderCircle className="spin" size={18} /> : <Gamepad2 size={18} />} {loading ? 'Подключаем...' : 'Войти в комнату'} <ArrowRight size={17} /></button></form></div>;
}

function PlayerGame({ session, snapshot }) {
  const countdown = useCountdown(snapshot?.deadline_at);
  const [selected, setSelected] = useState([]);
  const [textAnswer, setTextAnswer] = useState('');
  const [submitted, setSubmitted] = useState(false);
  const socket = useRef(null);
  useEffect(() => { socket.current = window.__quizSocket; }, []);
  useEffect(() => { setSelected([]); setTextAnswer(''); setSubmitted(false); }, [snapshot?.current_question?.id]);
  const choose = (id) => { if (snapshot?.state !== 'QUESTION_ACTIVE' || submitted) return; setSelected([id]); };
  const submit = () => { if ((snapshot?.current_question?.question_type === 'text' ? !textAnswer.trim() : !selected.length) || submitted || !socket.current) return; socket.current.send(JSON.stringify({ event: 'player.answer.submit', payload: { command_id: crypto.randomUUID(), question_id: snapshot.current_question.id, selected_option_ids: selected, text_answer: snapshot.current_question.question_type === 'text' ? textAnswer : null } })); setSubmitted(true); };
  const state = snapshot?.state || 'LOBBY';
  if (state === 'LOBBY') return <div className="player-wait"><div className="pulse-icon"><Radio size={28} /></div><h2>Вы в игре</h2><p className="muted">Смотрите на экран ведущего. Игра начнётся совсем скоро.</p><div className="player-name">{session.nickname}</div><span className="soft-status"><span className="status-dot" /> Подключено</span></div>;
  if (state === 'QUESTION_INTRO') return <div className="player-wait"><div className="question-number">Вопрос {snapshot.question_position}</div><h2>Приготовьтесь</h2><p className="muted">Варианты появятся через несколько секунд.</p><div className="big-countdown">{countdown ?? 3}</div></div>;
  if (state === 'ANSWER_REVEAL') return <div className="result-stage"><div className={snapshot.correct ? 'result-icon correct' : 'result-icon wrong'}>{snapshot.correct ? <CheckCircle2 size={36} /> : <XCircle size={36} />}</div><span className="result-label">{snapshot.correct ? 'Верно' : 'Не в этот раз'}</span><h2>{snapshot.points ? `+${snapshot.points} очков` : '0 очков'}</h2><p className="muted">Текущее место: <strong>{snapshot.rank || '—'}</strong></p>{snapshot.correct_text && <p>Правильный ответ: {snapshot.correct_text}</p>}{snapshot.explanation && <div className="explanation">{snapshot.explanation}</div>}</div>;
  if (state === 'LEADERBOARD' || state === 'FINISHED') return <div className="player-leaderboard"><div className="trophy-line"><Trophy size={27} /> {state === 'FINISHED' ? 'Игра завершена' : 'Рейтинг'}</div><h2>{state === 'FINISHED' ? 'Отличная игра!' : 'Топ игроков'}</h2><Leaderboard top={snapshot.top || snapshot.podium} self={snapshot.self} /></div>;
  return <div className="player-question"><div className="player-question-meta"><span>Вопрос {snapshot.question_position}</span><span className={countdown !== null && countdown <= 5 ? 'timer urgent' : 'timer'}><Clock3 size={16} /> {countdown ?? '--'}</span></div>{snapshot.question_count > 0 && <div className="question-progress" role="progressbar" aria-label="Прогресс вопросов" aria-valuemin={0} aria-valuemax={snapshot.question_count} aria-valuenow={snapshot.question_position}><span style={{ width: `${Math.min(100, snapshot.question_position / snapshot.question_count * 100)}%` }} /></div>}<h2>{snapshot.current_question?.prompt}</h2>{snapshot.current_question?.question_type === 'text' ? <input aria-label="Ваш ответ" placeholder="Напишите ответ" value={textAnswer} disabled={submitted || state !== 'QUESTION_ACTIVE'} onChange={(event) => setTextAnswer(event.target.value)} /> : <div className="player-options">{snapshot.current_question?.options.map((option) => <button key={option.id} className={selected.includes(option.id) ? 'player-option selected' : 'player-option'} onClick={() => choose(option.id)}><span>{String.fromCharCode(64 + option.position)}</span>{option.text}{selected.includes(option.id) && <Check size={18} />}</button>)}</div>}<button className="primary-button wide" disabled={(snapshot.current_question?.question_type === 'text' ? !textAnswer.trim() : !selected.length) || submitted} onClick={submit}>{submitted ? <CheckCircle2 size={18} /> : <Send size={18} />} {submitted ? 'Ответ принят' : 'Ответить'}</button></div>;
}

function Leaderboard({ top = [], self }) {
  return <div className="leaderboard">{top.slice(0, 5).map((player) => <div className="leader-row" key={player.player_id}><span className="rank">{player.rank}</span><span className="leader-name">{player.nickname}</span><strong>{player.score}</strong></div>)}{self && <div className="self-row"><span>Вы</span><strong>#{self.rank} · {self.score}</strong></div>}</div>;
}

function Confetti() {
  return <div className="confetti" aria-hidden="true">{Array.from({ length: 18 }, (_, index) => <i key={index} style={{ '--i': index }} />)}</div>;
}

function ShieldIcon() { return <span className="shield-icon" aria-hidden="true">✓</span>; }

export default App;
