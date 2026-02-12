// MongoDB migration script for private bot fields.
// Run this script against the target database before deployment.

db.sop_domains.updateMany(
  {},
  {
    $set: {
      is_private: false,
      whitelisted_users: [],
    },
  }
);

db.sop_domains.createIndex({ is_private: 1 });
db.sop_domains.createIndex({ whitelisted_users: 1 });
db.sop_domains.createIndex({ is_private: 1, whitelisted_users: 1 });

print("Privacy fields added to sop_domains.");
print("Indexes created for private bot filtering.");


// How to run the migration now
// From project root (EKAM), run with mongosh inside the Mongo container:
// docker compose exec -T mongodb mongosh \  
// --username "$MONGO_INITDB_ROOT_USERNAME" \  
// --password "$MONGO_INITDB_ROOT_PASSWORD" \  
// --authenticationDatabase admin \  
// "$MONGO_INITDB_DATABASE" \  
// < Backend/backend/migrations/add_privacy_fields.js

// Then verify:
// docker compose exec mongodb mongosh \  
// --username "$MONGO_INITDB_ROOT_USERNAME" \  
// --password "$MONGO_INITDB_ROOT_PASSWORD" \ 
// --authenticationDatabase admin \  "$MONGO_INITDB_DATABASE" \  
// --eval 'db.sop_domains.findOne({}, {name:1,is_private:1,whitelisted_users:1})'