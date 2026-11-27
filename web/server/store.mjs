import {ScoutError,randomToken} from './common.mjs';
export const dayKey = now => new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(now));
export class Store {
  constructor(db,clock=Date.now) {this.db=db;this.clock=clock;}
  async get(id,token) {
    const row=await this.db.prepare('SELECT * FROM scout_jobs WHERE id=? AND token_hash=? AND expires_at>?').bind(id,token,this.clock()).first();
    if(!row)throw new ScoutError('This research session was not found or has expired.',404,'not_found');
    return {...row,state:JSON.parse(row.state)};
  }
  async create(id,token,ip,state) {
    const now=this.clock(),day=dayKey(now);
    await this.db.prepare('DELETE FROM scout_jobs WHERE expires_at<=?').bind(now).run();
    await this.db.prepare('DELETE FROM scout_usage WHERE created_at<?').bind(now-7*86400000).run();
    const result=await this.db.prepare(`INSERT OR IGNORE INTO scout_jobs (id,token_hash,ip_hash,day,state,created_at,expires_at)
      SELECT ?,?,?,?,?,?,? WHERE (SELECT COUNT(*) FROM scout_jobs WHERE ip_hash=? AND day=?)<3
      AND (SELECT COUNT(*) FROM scout_jobs WHERE status='running' AND lease_until>?)<4
      AND (SELECT COUNT(*) FROM scout_jobs WHERE day=?)<100`).bind(id,token,ip,day,JSON.stringify(state),now,now+86400000,ip,day,now,day).run();
    if(!result.meta.changes) {
      try{return await this.get(id,token);}catch{throw new ScoutError('The demo is busy or this network has reached its daily research limit. Try again later.',429,'rate_limit');}
    }
    return this.get(id,token);
  }
  async acquire(row) {
    const now=this.clock(),lease=randomToken();
    // An abandoned paid step must never be retried: the provider may already have billed it.
    if(row.lease && row.lease_until<=now) {
      row.state.errors.push({stage:row.state.stage,message:'A research step was interrupted. Its outcome is uncertain, so it was not retried.'});
      await this.db.prepare("UPDATE scout_jobs SET status='failed',state=?,lease=NULL,lease_until=0 WHERE id=? AND lease=? AND lease_until<=?").bind(JSON.stringify(row.state),row.id,row.lease,now).run();
      throw new ScoutError('This research was interrupted. Available results are preserved.',409,'interrupted');
    }
    const result=await this.db.prepare(`UPDATE scout_jobs SET lease=?,lease_until=? WHERE id=? AND status='running' AND version=? AND lease IS NULL
      AND (SELECT COUNT(*) FROM scout_jobs WHERE lease_until>?)<4`).bind(lease,now+120000,row.id,row.version,now).run();
    return result.meta.changes?lease:null;
  }
  async finish(row,lease,state,status) {
    await this.db.prepare('UPDATE scout_jobs SET state=?,status=?,version=version+1,lease=NULL,lease_until=0 WHERE id=? AND lease=? AND version=? AND status=\'running\'')
      .bind(JSON.stringify(state),status,row.id,lease,row.version).run();
  }
  async reserve(id,amount,cap) {
    const now=this.clock(),day=dayKey(now);
    const result=await this.db.prepare(`INSERT OR IGNORE INTO scout_usage (id,day,amount,created_at)
      SELECT ?,?,?,? WHERE COALESCE((SELECT SUM(amount) FROM scout_usage WHERE day=?),0)+?<=?`)
      .bind(id,day,amount,now,day,amount,cap).run();
    if(!result.meta.changes)throw new ScoutError('Today’s demo budget is used or reserved. Please return tomorrow.',429,'budget_limit');
  }
  async settle(id,cost,reserved) {
    if(!Number.isSafeInteger(cost) || cost<0 || cost>reserved)throw new ScoutError('Provider usage exceeded the configured accounting bounds. Research stopped.',502,'usage_bounds');
    await this.db.prepare('UPDATE scout_usage SET amount=?,settled=1 WHERE id=? AND settled=0').bind(cost,id).run();
  }
  async cancel(id,token) {
    // Keep the rate-limit tombstone, erase the report. An in-flight step cannot resurrect it.
    await this.db.prepare("UPDATE scout_jobs SET status='deleted',state='{}',lease=NULL,lease_until=0 WHERE id=? AND token_hash=?").bind(id,token).run();
  }
}
