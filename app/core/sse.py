"""
Server-Sent Events (SSE) manager for real-time updates.
"""

import json
import asyncio
from typing import Dict, Set, Optional, Any
from datetime import datetime, timezone
from fastapi import Request
from sse_starlette.sse import EventSourceResponse
import logging

from app.core.logging import get_logger

logger = get_logger(__name__)


class SSEConnectionManager:
    """
    Manages Server-Sent Events connections for broadcasting real-time updates.
    """
    
    def __init__(self):
        # Store active connections by user_id
        self.connections: Dict[str, Set[asyncio.Queue]] = {}
        # Store connection metadata
        self.connection_metadata: Dict[str, Dict[str, Any]] = {}
    
    async def connect(self, user_id: str, queue: asyncio.Queue, request: Request) -> str:
        """
        Add a new connection for a user.
        
        Args:
            user_id: User ID
            queue: Queue for sending events to this connection
            request: HTTP request object
            
        Returns:
            Connection ID
        """
        connection_id = f"{user_id}_{datetime.now(timezone.utc).timestamp()}"
        
        # Add connection to user's connection set
        if user_id not in self.connections:
            self.connections[user_id] = set()
        
        self.connections[user_id].add(queue)
        
        # Store connection metadata
        self.connection_metadata[connection_id] = {
            "user_id": user_id,
            "queue": queue,
            "connected_at": datetime.now(timezone.utc),
            "client_ip": request.client.host,
            "user_agent": request.headers.get("user-agent", "")
        }
        
        logger.info(
            f"SSE connection established for user {user_id}",
            extra={
                "user_id": user_id,
                "connection_id": connection_id,
                "client_ip": request.client.host
            }
        )
        
        return connection_id
    
    async def disconnect(self, user_id: str, queue: asyncio.Queue):
        """
        Remove a connection.
        
        Args:
            user_id: User ID
            queue: Queue to remove
        """
        try:
            if user_id in self.connections:
                self.connections[user_id].discard(queue)
                
                # Clean up empty user connection sets
                if not self.connections[user_id]:
                    del self.connections[user_id]
                
                # Remove from metadata
                connections_to_remove = [
                    conn_id for conn_id, metadata in self.connection_metadata.items()
                    if metadata["user_id"] == user_id and metadata["queue"] == queue
                ]
                
                for conn_id in connections_to_remove:
                    del self.connection_metadata[conn_id]
                
                logger.info(
                    f"SSE connection disconnected for user {user_id}",
                    extra={"user_id": user_id}
                )
        except Exception as e:
            logger.error(f"Error disconnecting SSE connection for user {user_id}: {str(e)}")
    
    async def broadcast_to_user(self, user_id: str, event_type: str, data: Dict[str, Any]):
        """
        Broadcast an event to all connections for a specific user.
        
        Args:
            user_id: User ID
            event_type: Event type (e.g., "job_progress", "job_status")
            data: Event data
        """
        if user_id not in self.connections:
            return
        
        failed_connections = []
        
        for queue in self.connections[user_id]:
            try:
                event_data = {
                    "type": event_type,
                    "data": data,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
                
                # Put event in queue (non-blocking)
                queue.put_nowait(json.dumps(event_data))
                
            except asyncio.QueueFull:
                logger.warning(
                    f"SSE queue full for user {user_id}",
                    extra={"user_id": user_id}
                )
                failed_connections.append(queue)
            except Exception as e:
                logger.error(
                    f"Failed to send SSE event to user {user_id}: {str(e)}",
                    extra={"user_id": user_id}
                )
                failed_connections.append(queue)
        
        # Clean up failed connections
        for failed_queue in failed_connections:
            await self.disconnect(user_id, failed_queue)
        
        logger.debug(
            f"Broadcasted {event_type} event to user {user_id}",
            extra={
                "user_id": user_id,
                "event_type": event_type,
                "active_connections": len(self.connections.get(user_id, []))
            }
        )
    
    async def stop_connection(self, user_id: str, queue: asyncio.Queue):
        """
        Stop a specific SSE connection by sending a stop signal.
        
        Args:
            user_id: User ID
            queue: Queue to stop
        """
        try:
            # Send stop signal to the queue
            queue.put_nowait("__STOP__")
            logger.debug(f"Sent stop signal for user {user_id}")
        except Exception as e:
            logger.error(f"Failed to stop SSE connection for user {user_id}: {str(e)}")
    
    async def stop_all_connections(self, user_id: str):
        """
        Stop all SSE connections for a user.
        
        Args:
            user_id: User ID
        """
        if user_id in self.connections:
            queues_to_stop = list(self.connections[user_id])
            for queue in queues_to_stop:
                await self.stop_connection(user_id, queue)
    
    async def broadcast_job_progress(self, user_id: str, job_id: str, progress: int, 
                                   step: str = None, message: str = None):
        """
        Broadcast job progress update.
        
        Args:
            user_id: User ID
            job_id: Job ID
            progress: Progress percentage (0-100)
            step: Current step description
            message: Progress message
        """
        await self.broadcast_to_user(user_id, "job_progress", {
            "job_id": job_id,
            "progress": progress,
            "step": step,
            "message": message
        })
    
    async def broadcast_job_status(self, user_id: str, job_id: str, status: str, 
                                 error_message: str = None):
        """
        Broadcast job status update.
        
        Args:
            user_id: User ID
            job_id: Job ID
            status: New status
            error_message: Error message if failed
        """
        await self.broadcast_to_user(user_id, "job_status", {
            "job_id": job_id,
            "status": status,
            "error_message": error_message
        })
    
    async def broadcast_job_completed(self, user_id: str, job_id: str, result: Dict[str, Any]):
        """
        Broadcast job completion event.
        
        Args:
            user_id: User ID
            job_id: Job ID
            result: Job result
        """
        await self.broadcast_to_user(user_id, "job_completed", {
            "job_id": job_id,
            "result": result
        })
    
    async def broadcast_job_log(self, user_id: str, job_id: str, level: str, message: str):
        """
        Broadcast job log entry.
        
        Args:
            user_id: User ID
            job_id: Job ID
            level: Log level
            message: Log message
        """
        await self.broadcast_to_user(user_id, "job_log", {
            "job_id": job_id,
            "level": level,
            "message": message,
            "timestamp": datetime.now(timezone.utc).isoformat()
        })
    
    def get_connection_stats(self) -> Dict[str, Any]:
        """
        Get connection statistics.
        
        Returns:
            Connection statistics
        """
        total_connections = sum(len(connections) for connections in self.connections.values())
        active_users = len(self.connections)
        
        return {
            "total_connections": total_connections,
            "active_users": active_users,
            "users": [
                {
                    "user_id": user_id,
                    "connections": len(connections)
                }
                for user_id, connections in self.connections.items()
            ]
        }


# Global SSE manager instance
sse_manager = SSEConnectionManager()


async def generate_sse_events(user_id: str, queue: asyncio.Queue):
    """
    Generate SSE events for a connection.

    Args:
        user_id: User ID
        queue: Event queue for this connection

    Yields:
        Server-sent events
    """
    try:
        # Send initial connection event
        yield {
            "event": "connected",
            "data": json.dumps({
                "message": "Connected to real-time updates",
                "user_id": user_id,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
        }

        while True:
            try:
                # Wait for event with timeout
                event_data = await asyncio.wait_for(queue.get(), timeout=30.0)

                # Check for stop signal
                if event_data == "__STOP__":
                    break

                # Send the event
                yield {
                    "event": "update",
                    "data": event_data
                }

            except asyncio.TimeoutError:
                # Send ping to keep connection alive
                yield {
                    "event": "ping",
                    "data": json.dumps({
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    })
                }
            except asyncio.CancelledError:
                # Handle cancellation gracefully
                break

    except generator.Exit:
        logger.info(f"SSE generator exiting for user {user_id}")
    except asyncio.CancelledError:
        logger.info(f"SSE generator cancelled for user {user_id}")
    except Exception as e:
        logger.error(f"SSE generator error for user {user_id}: {str(e)}")
    finally:
        # Clean up connection
        try:
            await sse_manager.disconnect(user_id, queue)
        except Exception as e:
            logger.error(f"Error cleaning up SSE connection for user {user_id}: {str(e)}")
