// Replaces the key and OpenAI inside the page. Cites the first passage offered.
Object.assign(vault, {
  ready: () => true,
  embed: async () => { throw new Error('offline'); },
  generate: async body => {
    const sent = JSON.parse(body.messages[1].content);
    window.lastSent = sent;
    return {topic:'life', evidence_id:Object.keys(sent.evidence)[0], translation:'先看清楚這件事。',
      need:'advice', life_ids:[], reply:'先做眼前這一步，其他的明天再說。', question:'你想從哪裡開始？', ...window.fakeDraft};
  }
});
personalModel(true);
