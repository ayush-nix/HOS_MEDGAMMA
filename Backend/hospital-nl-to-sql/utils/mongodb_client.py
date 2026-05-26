"""
MongoDB client for hospital chat storage
"""
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, PyMongoError
import logging

logger = logging.getLogger("hospital.mongodb")

class HospitalMongoClient:
    """MongoDB client for hospital application chat storage"""
    
    def __init__(self):
        self.client = None
        self.db = None
        self.chats_collection = None
        self.sessions_collection = None
        self._connect()
    
    def _connect(self):
        """Initialize MongoDB connection"""
        try:
            # Get MongoDB connection string from environment
            mongo_url = os.getenv("MONGODB_CONNECTION_STRING", "mongodb://localhost:27017")
            db_name = os.getenv("MONGO_DB_HOSPITAL", "hospital_chats")
            
            self.client = MongoClient(mongo_url, serverSelectionTimeoutMS=5000)
            
            # Test connection
            self.client.admin.command('ping')
            
            self.db = self.client[db_name]
            self.chats_collection = self.db["chat_messages"]
            self.sessions_collection = self.db["chat_sessions"]
            
            # Create indexes for better performance
            self.chats_collection.create_index([("user_id", 1), ("session_id", 1), ("timestamp", 1)])
            self.chats_collection.create_index([("user_id", 1), ("timestamp", -1)])
            self.sessions_collection.create_index([("user_id", 1)])
            self.sessions_collection.create_index([("created_at", -1)])
            
            logger.info("MongoDB connection established successfully")
            
        except ConnectionFailure as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise
        except Exception as e:
            logger.error(f"Error initializing MongoDB client: {e}")
            raise
    
    def create_chat_session(self, user_id: str, session_name: Optional[str] = None) -> str:
        """Create a new chat session"""
        try:
            session_data = {
                "user_id": user_id,
                "name": session_name or "New Chat",
                "created_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
                "message_count": 0
            }
            
            result = self.sessions_collection.insert_one(session_data)
            session_id = str(result.inserted_id)
            
            logger.info(f"Created chat session {session_id} for user {user_id}")
            return session_id
            
        except PyMongoError as e:
            logger.error(f"Error creating chat session: {e}")
            raise
    
    def add_chat_message(self, session_id: str, user_id: str, role: str, content: str, 
                        sql_query: Optional[str] = None, query_result: Optional[Dict] = None,
                        sources: Optional[List] = None) -> str:
        """Add a message to a chat session"""
        try:
            message_data = {
                "session_id": session_id,
                "user_id": user_id,
                "role": role,  # 'user' or 'assistant'
                "content": content,
                "timestamp": datetime.utcnow(),
                "sql_query": sql_query,
                "query_result": query_result,
                "sources": sources or []
            }
            
            result = self.chats_collection.insert_one(message_data)
            message_id = str(result.inserted_id)
            
            # Update session timestamp and message count
            self.sessions_collection.update_one(
                {"_id": session_id},
                {
                    "$set": {"updated_at": datetime.utcnow()},
                    "$inc": {"message_count": 1}
                }
            )
            
            logger.info(f"Added message {message_id} to session {session_id}")
            return message_id
            
        except PyMongoError as e:
            logger.error(f"Error adding chat message: {e}")
            raise
    
    def get_user_chat_history(self, user_id: str) -> List[Dict]:
        """Get all chat sessions for a user with their messages"""
        try:
            # Get all sessions for the user
            sessions = list(self.sessions_collection.find(
                {"user_id": user_id}
            ).sort("created_at", -1))
            
            result = []
            for session in sessions:
                session_id = str(session["_id"])
                
                # Get all messages for this session
                messages = list(self.chats_collection.find(
                    {"session_id": session_id, "user_id": user_id}
                ).sort("timestamp", 1))
                
                # Format messages
                formatted_messages = []
                for msg in messages:
                    formatted_msg = {
                        "role": msg["role"],
                        "content": msg["content"],
                        "timestamp": msg["timestamp"],
                        "sources": msg.get("sources", [])
                    }
                    if msg["role"] == "assistant":
                        formatted_msg["sql_query"] = msg.get("sql_query")
                        formatted_msg["query_result"] = msg.get("query_result")
                    formatted_messages.append(formatted_msg)
                
                result.append({
                    "chat_id": session_id,
                    "name": session.get("name", "New Chat"),
                    "created_at": session["created_at"],
                    "updated_at": session["updated_at"],
                    "messages": formatted_messages
                })
            
            return result
            
        except PyMongoError as e:
            logger.error(f"Error getting chat history: {e}")
            raise
    
    def get_chat_session(self, session_id: str, user_id: str) -> Optional[Dict]:
        """Get a specific chat session with messages"""
        try:
            # Get session
            session = self.sessions_collection.find_one({
                "_id": session_id,
                "user_id": user_id
            })
            
            if not session:
                return None
            
            # Get messages
            messages = list(self.chats_collection.find(
                {"session_id": session_id, "user_id": user_id}
            ).sort("timestamp", 1))
            
            # Format messages
            formatted_messages = []
            for msg in messages:
                formatted_msg = {
                    "role": msg["role"],
                    "content": msg["content"],
                    "timestamp": msg["timestamp"],
                    "sources": msg.get("sources", [])
                }
                if msg["role"] == "assistant":
                    formatted_msg["sql_query"] = msg.get("sql_query")
                    formatted_msg["query_result"] = msg.get("query_result")
                formatted_messages.append(formatted_msg)
            
            return {
                "chat_id": session_id,
                "name": session.get("name", "New Chat"),
                "created_at": session["created_at"],
                "updated_at": session["updated_at"],
                "messages": formatted_messages
            }
            
        except PyMongoError as e:
            logger.error(f"Error getting chat session: {e}")
            raise
    
    def rename_chat_session(self, session_id: str, user_id: str, new_name: str) -> bool:
        """Rename a chat session"""
        try:
            result = self.sessions_collection.update_one(
                {"_id": session_id, "user_id": user_id},
                {"$set": {"name": new_name, "updated_at": datetime.utcnow()}}
            )
            
            return result.modified_count > 0
            
        except PyMongoError as e:
            logger.error(f"Error renaming chat session: {e}")
            raise
    
    def delete_chat_session(self, session_id: str, user_id: str) -> bool:
        """Delete a chat session and all its messages"""
        try:
            # Delete messages first
            self.chats_collection.delete_many({
                "session_id": session_id,
                "user_id": user_id
            })
            
            # Delete session
            result = self.sessions_collection.delete_one({
                "_id": session_id,
                "user_id": user_id
            })
            
            return result.deleted_count > 0
            
        except PyMongoError as e:
            logger.error(f"Error deleting chat session: {e}")
            raise
    
    def close(self):
        """Close MongoDB connection"""
        if self.client:
            self.client.close()
            logger.info("MongoDB connection closed")

# Global instance
mongo_client = HospitalMongoClient()
