// mongosh "mongodb://localhost:27017/repair" db/queries.js
printjson(db.extractions.findOne());                       // one saved document
printjson(db.decision_logs.find({ needs_human: true },     // cases sent to a human
  { _id: 0, ref: 1, priority: 1, reason: 1 }).toArray());
