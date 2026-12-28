import { DatabaseSync } from 'node:sqlite';

const quote = name => '"' + name.replaceAll('"', '""') + '"';
const literal = value => value?.sql ?? (value === null ? 'NULL'
  : typeof value === 'boolean' ? String(Number(value))
  : typeof value === 'number' ? String(value) : "'" + String(value).replaceAll("'", "''") + "'");

function column(type, name, mode) {
  return {
    type, name, mode, flags: {},
    notNull() { this.flags.notNull = true; return this; },
    primaryKey({ autoIncrement = false } = {}) { this.flags.pk = true; this.flags.auto = autoIncrement; return this; },
    unique() { this.flags.unique = true; return this; },
    constraint(value) { this.flags.constraint = value; return this; },
    default(value) { this.flags.default = value; return this; },
  };
}

function bind(bindings = {}) {
  return Object.fromEntries(Object.entries(bindings).map(([key, value]) => [
    key.replace(/^:/, ''), typeof value === 'boolean' ? Number(value) : value,
  ]));
}

function valueFor(col, value) {
  return col.mode === 'json' && value != null ? JSON.stringify(value) : value;
}

export function createSqliteSdk() {
  const native = new DatabaseSync(':memory:');
  const tables = [];
  const dsl = {
    integer: name => column('INTEGER', name),
    text: name => column('TEXT', name),
    real: name => column('REAL', name),
    boolean: name => column('INTEGER', name, 'boolean'),
    json: name => column('TEXT', name, 'json'),
    sql: (strings, ...values) => ({ sql: strings.map((s, i) => (i ? literal(values[i - 1]) : '') + s).join('') }),
    primaryKey: ({ columns }) => ({ pk: columns }),
    index: name => ({ on: (...columns) => ({ name, columns }) }),
    uniqueIndex: name => ({ on: (...columns) => ({ name, columns, unique: true }) }),
    desc: col => ({ col, direction: 'DESC' }),
    asc: col => ({ col, direction: 'ASC' }),
    lt: (col, value) => ({ col, value, operator: '<' }),
    gt: (col, value) => ({ col, value, operator: '>' }),
    eq: (col, value) => ({ col, value, operator: '=' }),
    and: (...predicates) => predicates,
    table(name, cols, build) {
      const constraints = Object.values(build?.(cols) || []);
      const declarations = Object.values(cols).map(col => {
        const flags = col.flags;
        return [quote(col.name), col.type, flags.pk && 'PRIMARY KEY', flags.auto && 'AUTOINCREMENT',
          flags.notNull && 'NOT NULL', flags.unique && 'UNIQUE',
          Object.hasOwn(flags, 'default') && 'DEFAULT ' + literal(flags.default), flags.constraint].filter(Boolean).join(' ');
      });
      for (const item of constraints) if (item.pk) declarations.push('PRIMARY KEY (' + item.pk.map(col => quote(col.name)).join(', ') + ')');
      native.exec(`CREATE TABLE IF NOT EXISTS ${quote(name)} (${declarations.join(', ')})`);
      for (const item of constraints) if (item.columns) {
        native.exec(`CREATE ${item.unique ? 'UNIQUE ' : ''}INDEX IF NOT EXISTS ${quote(item.name)} ON ${quote(name)} (${item.columns.map(col => quote(col.name)).join(', ')})`);
      }
      tables.push({ name, cols });
      return { tableName: name, ...cols };
    },
  };
  function predicate(conditions, params) {
    const items = conditions.flat(Infinity).filter(Boolean);
    if (!items.length) return '';
    return ' WHERE ' + items.map(({ col, value, operator }, index) => {
      const key = 'p' + index;
      params[key] = valueFor(col, value);
      return `${quote(col.name)} ${operator} :${key}`;
    }).join(' AND ');
  }
  function assignments(values, table, params) {
    return Object.entries(values).filter(([, value]) => value !== undefined).map(([key, value], i) => {
      const name = 'a' + i;
      params[name] = valueFor(table[key], value);
      return quote(table[key].name) + '=:' + name;
    }).join(', ');
  }
  const db = {
    async all(query, bindings) { return native.prepare(query?.sql ?? query).all(bind(bindings)); },
    async get(query, bindings) { return native.prepare(query?.sql ?? query).get(bind(bindings)) ?? null; },
    async run(query, bindings) {
      const source = query?.sql ?? query;
      const prepared = native.prepare(source);
      if (/RETURNING/i.test(source)) {
        const rows = prepared.all(bind(bindings));
        return { rows, rowsAffected: rows.length };
      }
      const result = prepared.run(bind(bindings));
      return { rows: [], rowsAffected: result.changes, lastInsertRowid: result.lastInsertRowid };
    },
    select(projection) {
      let table, max = null, skip = 0;
      let conditions = [], order = [];
      const builder = {
        from(value) { table = value; return this; },
        where(...values) { conditions = values; return this; },
        orderBy(...values) { order = values; return this; },
        limit(value) { max = value; return this; },
        offset(value) { skip = value; return this; },
        async all() {
          const params = {};
          const selected = Object.entries(projection ?? table).filter(([, col]) => col?.name || col?.sql);
          const fields = selected.map(([alias, col]) => (col.sql ?? quote(col.name)) + ' AS ' + quote(alias)).join(', ');
          let statement = `SELECT ${fields} FROM ${quote(table.tableName)}` + predicate(conditions, params);
          if (order.length) statement += ' ORDER BY ' + order.map(item => quote((item.col ?? item).name) + (item.direction ? ' ' + item.direction : '')).join(', ');
          if (max !== null || skip) statement += ` LIMIT ${max ?? -1} OFFSET ${skip}`;
          return (await db.all(statement, params)).map(row => Object.fromEntries(selected.map(([key, col]) => [
            key, col.mode === 'json' && row[key] != null ? JSON.parse(row[key]) : col.mode === 'boolean' && row[key] != null ? Boolean(row[key]) : row[key],
          ])));
        },
        async get() { return (await this.all())[0] ?? null; },
        then(resolve, reject) { return this.all().then(resolve, reject); },
      };
      return builder;
    },
    insert(table) {
      let values, conflict;
      return {
        values(value) { values = value; return this; },
        onConflictDoUpdate(value) { conflict = value; return this; },
        onConflictDoNothing(value = {}) { conflict = value; return this; },
        async run() {
          const entries = Object.entries(values).filter(([, value]) => value !== undefined);
          const params = Object.fromEntries(entries.map(([key, value], i) => ['v' + i, valueFor(table[key], value)]));
          const cols = entries.map(([key]) => quote(table[key].name)).join(', ');
          let statement = `INSERT INTO ${quote(table.tableName)} (${cols}) VALUES (${entries.map((_, i) => ':v' + i).join(', ')})`;
          if (conflict) {
            const target = [conflict.target].flat().filter(Boolean).map(col => quote(col.name)).join(', ');
            statement += ' ON CONFLICT' + (target ? ' (' + target + ')' : '') +
              (conflict.set ? ' DO UPDATE SET ' + assignments(conflict.set, table, params) : ' DO NOTHING');
          }
          return db.run(statement, params);
        },
        then(resolve, reject) { return this.run().then(resolve, reject); },
      };
    },
    update(table) {
      let patch, conditions = [];
      return {
        set(value) { patch = value; return this; },
        where(...values) { conditions = values; return this; },
        async run() {
          const params = {};
          const set = assignments(patch, table, params);
          return db.run(`UPDATE ${quote(table.tableName)} SET ${set}` + predicate(conditions, params), params);
        },
      };
    },
    delete(table) {
      let conditions = [];
      return {
        where(...values) { conditions = values; return this; },
        async run() {
          const params = {};
          return db.run(`DELETE FROM ${quote(table.tableName)}` + predicate(conditions, params), params);
        },
      };
    },
    async $count(table, where) {
      const params = {};
      return (await db.get(`SELECT count(*) AS n FROM ${quote(table.tableName)}` + predicate([where], params), params)).n;
    },
  };
  return { native, tables, db, dsl };
}
