// Tiny IndexedDB key/value store for things too big for localStorage (uploaded
// logos, rendered label artwork). Falls back to memory when IndexedDB is blocked.
const DB = 'northline';
const STORE = 'kv';
const memory = new Map();
let dbp = null;

function open() {
  if (dbp) return dbp;
  dbp = new Promise((resolve) => {
    try {
      const req = indexedDB.open(DB, 1);
      req.onupgradeneeded = () => req.result.createObjectStore(STORE);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch { resolve(null); }
  });
  return dbp;
}

function tx(db, mode, fn) {
  return new Promise((resolve) => {
    try {
      const t = db.transaction(STORE, mode);
      const req = fn(t.objectStore(STORE));
      t.oncomplete = () => resolve(req ? req.result : undefined);
      t.onerror = () => resolve(undefined);
    } catch { resolve(undefined); }
  });
}

export async function idbGet(key) {
  const db = await open();
  if (!db) return memory.get(key);
  return tx(db, 'readonly', (s) => s.get(key));
}

export async function idbSet(key, value) {
  const db = await open();
  if (!db) { memory.set(key, value); return; }
  await tx(db, 'readwrite', (s) => s.put(value, key));
}

export async function idbDel(key) {
  const db = await open();
  if (!db) { memory.delete(key); return; }
  await tx(db, 'readwrite', (s) => s.delete(key));
}
