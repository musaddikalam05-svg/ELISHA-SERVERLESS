import { db } from 'sdk';

const now = () => new Date().toISOString().replace('T',' ').replace('Z','');
const integerId = value => {
  const n=Number(value);
  if(!Number.isSafeInteger(n))throw new TypeError('Invalid integer ID');
  return n;
};
function params(record) {
  return Object.fromEntries(Object.entries(record).map(([key,value])=>[':'+key,value instanceof Date?value.toISOString().replace('T',' ').replace('Z',''):typeof value==='boolean'?Number(value):value]));
}
async function create(table,record) {
  const keys=Object.keys(record);
  const result=await db.run('INSERT INTO '+table+' ('+keys.join(',')+') VALUES ('+keys.map(k=>':'+k).join(',')+') RETURNING *',params(record));
  return result.rows[0];
}
async function byId(table,id) { return db.get('SELECT * FROM '+table+' WHERE id=:id',{':id':integerId(id)}); }
async function update(table,id,record) {
  if (table === 'groups' && Object.keys(record).length) record={...record,updated_at:Date.now()/1000};
  const keys=Object.keys(record);
  if(!keys.length)return byId(table,id);
  const result=await db.run('UPDATE '+table+' SET '+keys.map(k=>k+'=:'+k).join(',')+' WHERE id=:id RETURNING *',params({...record,id:integerId(id)}));
  return result.rows[0] || null;
}
function defined(record) {
  return Object.fromEntries(Object.entries(record).filter(([,value])=>value!==undefined && value!==null));
}
export class UserRepository {
  async get_by_id(user_id){return byId('users',user_id);}
  async get_or_create(user_id,{username=null,first_name=null,last_name=null}={}) {
    const user=await this.get_by_id(user_id);
    const record={username,first_name,last_name,updated_at:Date.now()/1000};
    return user?update('users',user_id,record):create('users',{id:integerId(user_id),...record,created_at:now()});
  }
}
export class GroupRepository {
  async create(group_id,title,chat_type,{is_bot_admin=false,is_approved=false}={}) {
    return create('groups',{id:integerId(group_id),title,chat_type,is_bot_admin,is_approved,created_at:now(),updated_at:Date.now()/1000});
  }
  async get_by_id(group_id){return byId('groups',group_id);}
  async list_approved(){return db.all('SELECT * FROM groups WHERE is_approved=1 ORDER BY title ASC');}
  async set_mute(group_id,enabled,mute_until=null){return update('groups',group_id,{mute_enabled:enabled,mute_until:enabled?mute_until:null});}
  async update_status(group_id,{is_bot_admin=null,is_approved=null}={}){return update('groups',group_id,defined({is_bot_admin,is_approved}));}
}
export class QuestionRepository {
  async create(quiz_id,question_text,option_a,option_b,option_c,option_d,correct_option,explanation=null,chapter=null,image_file_id=null,question_type='normal') {
    return create('questions',{quiz_id,question_text,option_a,option_b,option_c,option_d,correct_option,explanation,chapter,image_file_id,question_type:question_type || 'normal',created_at:now()});
  }
  async get_by_id(question_id){return byId('questions',question_id);}
  async list_by_quiz(quiz_id){return db.all('SELECT * FROM questions WHERE quiz_id=:id ORDER BY id ASC',{':id':quiz_id});}
}
export class QuizRepository {
  async create(title,description=null,subject=null,target_chat_id=null,target_thread_id=null) {
    return create('quizzes',{title,description,subject,target_chat_id,target_thread_id,status:'draft',created_at:now(),updated_at:now()});
  }
  async get_by_id(quiz_id){return byId('quizzes',quiz_id);}
  async list_all(){return db.all('SELECT * FROM quizzes ORDER BY id DESC');}
}
export class QuizRunRepository {
  async create(quiz_id,scheduled_at=null,seconds_per_question=60,status='scheduled',subject=null,target_chat_id=null,target_thread_id=null) {
    return create('quiz_runs',{quiz_id,status,scheduled_at,seconds_per_question,subject,target_chat_id,target_thread_id,created_at:now()});
  }
  async get_by_id(run_id){return byId('quiz_runs',run_id);}
  async list_by_quiz(quiz_id){return db.all('SELECT * FROM quiz_runs WHERE quiz_id=:id ORDER BY id DESC',{':id':quiz_id});}
  async claim_scheduled(run_id,started_at) {
    const result=await db.run("UPDATE quiz_runs SET status='running', started_at=:started_at WHERE id=:id AND status='scheduled' RETURNING *",params({id:run_id,started_at}));
    return result.rows[0] || null;
  }
  async update_status(run_id,status,{started_at=null,ended_at=null}={}) {
    return update('quiz_runs',run_id,{status,...defined({started_at,ended_at})});
  }
  async list_scheduled(){return db.all("SELECT * FROM quiz_runs WHERE status='scheduled' AND scheduled_at IS NOT NULL ORDER BY scheduled_at ASC,id ASC");}
}
export class QuizAttemptRepository {
  async create(quiz_run_id,user_id,total_questions=0,started_at=null) {
    return create('quiz_attempts',{quiz_run_id,user_id,total_questions,started_at,score:0,correct_answers:0,created_at:now()});
  }
  async get_by_id(attempt_id){return byId('quiz_attempts',attempt_id);}
  async get_by_run_and_user(quiz_run_id,user_id){return db.get('SELECT * FROM quiz_attempts WHERE quiz_run_id=:run AND user_id=:uid',{':run':quiz_run_id,':uid':user_id});}
  async update_progress(attempt_id,{score=null,total_questions=null,correct_answers=null,started_at=null,submitted_at=null}={}) {
    return update('quiz_attempts',attempt_id,defined({score,total_questions,correct_answers,started_at,submitted_at}));
  }
}
export class QuestionResponseRepository {
  async create(attempt_id,question_id,selected_option,is_correct,answered_at=null) {
    return create('question_responses',{attempt_id,question_id,selected_option,is_correct,answered_at,created_at:now()});
  }
  async get_by_id(response_id){return byId('question_responses',response_id);}
  async get_by_attempt_and_question(attempt_id,question_id){return db.get('SELECT * FROM question_responses WHERE attempt_id=:aid AND question_id=:qid',{':aid':attempt_id,':qid':question_id});}
  async list_by_attempt(attempt_id){return db.all('SELECT * FROM question_responses WHERE attempt_id=:id ORDER BY id ASC',{':id':attempt_id});}
}
export class QuizPollMappingRepository {
  async create(quiz_run_id,question_id,poll_id){return create('quiz_poll_mappings',{quiz_run_id,question_id,poll_id,created_at:Date.now()/1000});}
  async get_by_poll_id(poll_id){return db.get('SELECT * FROM quiz_poll_mappings WHERE poll_id=:id',{':id':poll_id});}
  async get_by_run_and_question(quiz_run_id,question_id){return db.get('SELECT * FROM quiz_poll_mappings WHERE quiz_run_id=:run AND question_id=:qid',{':run':quiz_run_id,':qid':question_id});}
  async list_by_run(quiz_run_id){return db.all('SELECT * FROM quiz_poll_mappings WHERE quiz_run_id=:id ORDER BY id ASC',{':id':quiz_run_id});}
}
export class QuizManagerAccessRepository {
  async get(user_id,group_id){return db.get('SELECT * FROM quiz_manager_access WHERE user_id=:uid AND group_id=:gid',{':uid':user_id,':gid':group_id});}
  async is_enabled(user_id,group_id){const row=await this.get(user_id,group_id);return Boolean(row?.enabled);}
  async set_access(user_id,group_id,enabled) {
    const result=await db.run('INSERT INTO quiz_manager_access (user_id,group_id,enabled,created_at) VALUES (:uid,:gid,:on,:ts) ON CONFLICT(user_id,group_id) DO UPDATE SET enabled=excluded.enabled RETURNING *',{':uid':user_id,':gid':group_id,':on':Number(enabled),':ts':now()});
    return result.rows[0];
  }
  async list_for_group(group_id){return db.all('SELECT * FROM quiz_manager_access WHERE group_id=:id',{':id':group_id});}
  async delete_for_group(group_id){await db.run('DELETE FROM quiz_manager_access WHERE group_id=:id',{':id':group_id});}
  async delete_for_user_group(user_id,group_id){await db.run('DELETE FROM quiz_manager_access WHERE user_id=:uid AND group_id=:gid',{':uid':user_id,':gid':group_id});}
}
export class BotMessageRepository {
  async create(chat_id,message_id,chat_title,text='') {
    const values={chat_id,message_id,chat_title,text:text || '',created_at:now()};
    const result=await db.run('INSERT INTO bot_messages (chat_id,message_id,chat_title,text,created_at) VALUES (:chat_id,:message_id,:chat_title,:text,:created_at) ON CONFLICT(chat_id,message_id) DO NOTHING RETURNING *',params(values));
    return result.rows[0] || db.get('SELECT * FROM bot_messages WHERE chat_id=:chat_id AND message_id=:message_id',params({chat_id,message_id}));
  }
  async get_by_chat(chat_id,limit=20){return db.all('SELECT * FROM bot_messages WHERE chat_id=:id ORDER BY created_at DESC LIMIT :n',{':id':chat_id,':n':limit});}
  async get_by_id(message_db_id){return byId('bot_messages',message_db_id);}
  async delete_record(message_db_id){const row=await this.get_by_id(message_db_id);if(row)await db.run('DELETE FROM bot_messages WHERE id=:id',{':id':message_db_id});return row;}
}
