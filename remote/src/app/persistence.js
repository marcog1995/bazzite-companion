async function save(pc) {
  let saved;
  try { saved = await putPC(pc); }
  catch (error) {
    const records=await pcs();
    paired=records.map(record=>paired.find(entry=>entry.id===record.id&&
      (entry.serial??0)>(record.serial??0))||record);
    throw error;
  }
  const i = paired.findIndex(p => p.id === saved.id);
  if (i === -1) paired.push(saved); else if((paired[i].serial??0)<=(saved.serial??0))paired[i] = saved;
  return saved;
}

async function saveAppearance(pc, changes) {
  const saved=await patchPreferences(pc,changes,(left,right,key)=>key==='quickAccess'?
    equal(quickAccess(left),quickAccess(right)):equal(left,right));
  const i=paired.findIndex(entry=>entry.id===saved.id);
  if(i>=0&&(paired[i].serial??0)<=(saved.serial??0))paired[i]=saved;
  return saved;
}
