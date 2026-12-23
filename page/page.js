// The call button: gets a ticket, joins the room, plays the other side and shows what was said.
const NAMES = {
  coach: 'The coach',
  doctor: 'Praxis Doktor Weber',
  office: 'Bürgeramt',
  flat: 'Hausverwaltung Brandt',
  interview: 'The interviewer',
  english_interview: 'The interviewer',
  review: 'The coach, with your review',
};
const PROBLEMS = {
  NotAllowedError: 'The browser did not allow the microphone. Allow it next to the address and call again.',
  NotFoundError: 'No microphone found. Connect one and call again.',
  visitor: 'You have had your calls for today. Come back tomorrow.',
  day: 'The line has had all its calls for today. Come back tomorrow.',
};

const booth = document.querySelector('.booth');
const [who, clock, button, note, said] = ['who', 'clock', 'button', 'note', 'said'].map((id) => document.getElementById(id));

const PICK_UP_WITHIN = 12_000;
const BACK_WITHIN = 15_000;

let room = null;
let ticking = 0;
let waiting = 0;

function show(state, title, message) {
  booth.dataset.state = state;
  who.textContent = title;
  note.textContent = message;
  button.textContent = state === 'live' ? 'Hang up' : state === 'dialling' ? 'Calling' : 'Call';
  button.disabled = state === 'dialling';
}

function startClock() {
  const started = Date.now();
  const tick = () => {
    const seconds = Math.floor((Date.now() - started) / 1000);
    clock.textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
  };
  tick();
  ticking = setInterval(tick, 500);
}

// "Say <de>Guten Tag.</de>" becomes text with the right language on every part.
export function withLanguages(text, base) {
  const parts = document.createDocumentFragment();
  const open = [base];
  for (const piece of text.split(/(<\/?(?:de|en)>)/)) {
    const tag = piece.match(/^<(\/?)(de|en)>$/);
    if (tag) {
      if (!tag[1]) open.push(tag[2]);
      else if (open.length > 1) open.pop();
    } else if (piece) {
      const span = document.createElement('span');
      span.lang = open.at(-1);
      span.textContent = piece.replace(/<\/?[den]{0,2}$/, '');
      parts.append(span);
    }
  }
  return parts;
}

function addLine(speaker, className) {
  said.querySelector('.empty')?.remove();
  const line = document.createElement('li');
  line.className = className;
  const name = document.createElement('span');
  name.className = 'speaker';
  name.textContent = speaker;
  const words = document.createElement('span');
  line.append(name, words);
  said.append(line);
  return (text, base) => {
    words.replaceChildren(withLanguages(text, base));
    said.scrollTop = said.scrollHeight;
  };
}

const IN_ENGLISH = new Set(['coach', 'review', 'english_interview']);
const partOf = (participant) => participant?.attributes?.['trainer.part'] ?? 'coach';
const languageOf = (part) => (IN_ENGLISH.has(part) ? 'en' : 'de');

async function caption(reader, { identity }) {
  const mine = identity === room?.localParticipant.identity;
  if (mine) {
    const text = await reader.readAll();
    const [trainer] = room?.remoteParticipants.values() ?? [];
    if (reader.info.attributes?.['lk.transcription_final'] === 'true') {
      addLine('You, as heard', 'you')(text, languageOf(partOf(trainer)));
    }
    return;
  }
  const part = partOf(room?.remoteParticipants.get(identity));
  const base = languageOf(part);
  let text = '';
  let write = null;
  for await (const piece of reader) {
    text += piece;
    if (!text.trim()) continue;
    write ??= addLine(text.startsWith('<en>') ? NAMES.coach : NAMES[part], 'them');
    write(text, base);
  }
}

export async function call(microphone) {
  const { Room, RoomEvent, Track } = window.LivekitClient;
  show('dialling', 'Calling', 'One moment.');
  said.replaceChildren();
  let track = microphone;
  try {
    track ??= await window.LivekitClient.createLocalAudioTrack({
      echoCancellation: true, noiseSuppression: true, autoGainControl: true,
    });
    const response = await fetch('/call', { method: 'POST' });
    if (response.status === 429) throw Object.assign(new Error('a limit is reached'), { name: (await response.json()).limit });
    if (!response.ok) throw new Error(`no ticket: ${response.status}`);
    const { url, ticket, test } = await response.json();
    room = new Room();
    room.on(RoomEvent.TrackSubscribed, (remote) => remote.kind === Track.Kind.Audio && document.body.append(remote.attach()));
    room.on(RoomEvent.TrackUnsubscribed, (remote) => remote.detach().forEach((element) => element.remove()));
    room.on(RoomEvent.ParticipantAttributesChanged, (changed, participant) => {
      if ('trainer.part' in changed) who.textContent = NAMES[partOf(participant)];
    });
    room.on(RoomEvent.ParticipantDisconnected, () => room?.disconnect()); // nobody is left on the other end
    room.on(RoomEvent.Reconnecting, () => {
      note.textContent = 'The connection is gone. Trying again.';
      clearTimeout(waiting);
      waiting = setTimeout(() => room?.disconnect(), BACK_WITHIN);
    });
    room.on(RoomEvent.Reconnected, () => {
      clearTimeout(waiting);
      note.textContent = 'You are back on the line.';
    });
    room.on(RoomEvent.Disconnected, ended);
    room.registerTextStreamHandler('lk.transcription', caption);
    await room.connect(url, ticket);
    await room.localParticipant.publishTrack(track);
    startClock();
    show('live', NAMES.coach, test
      ? 'Test mode: real voices, but the answers and the review are fixed.'
      : 'Speak as on a normal phone. You can interrupt.');
    const calling = room;
    setTimeout(() => {
      if (room !== calling || calling.remoteParticipants.size) return;
      calling.disconnect();
      note.textContent = 'All lines are busy. Try again in a minute.';
    }, PICK_UP_WITHIN);
  } catch (problem) {
    console.error(problem);
    const failed = room;
    room = null;
    await failed?.disconnect();
    track?.stop(); // or the browser goes on showing that somebody listens
    show('idle', 'That did not work', PROBLEMS[problem.name] ?? 'The line is not reachable. Is the trainer running?');
  }
}

function ended() {
  clearInterval(ticking);
  clearTimeout(waiting);
  if (!room) return;
  room = null;
  show('over', 'Call ended', 'Call again whenever you like.');
}

button.addEventListener('click', () => (room ? room.disconnect() : call()));
