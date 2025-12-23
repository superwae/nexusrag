"""
API routes for retrieving logs with pagination, filtering, and sorting
"""
from flask import request, jsonify, g
from sqlalchemy import or_, desc, asc
from src.rag_knowledge_base.auth.middleware import require_auth
from src.rag_knowledge_base.auth.models import QueryLog, ActivityLog, Role
from src.rag_knowledge_base.auth.database import get_db_session


def register_log_routes(app):
    """Register log retrieval routes with the Flask app"""
    
    @app.route('/logs/queries', methods=['GET'])
    @require_auth
    def get_query_logs():
        """
        Get query logs with pagination, filtering, and sorting
        
        Query Parameters:
            - page: Page number (default: 1)
            - per_page: Items per page (default: 20, max: 100)
            - user_id: Filter by user ID (admins only, regular users always see their own)
            - question_type: Filter by question type
            - search: Search in question text
            - sort_by: Field to sort by (created_at, time_total_ms, etc.) (default: created_at)
            - sort_order: Sort order (asc, desc) (default: desc)
            - start_date: Filter logs after this date (ISO format)
            - end_date: Filter logs before this date (ISO format)
        
        Returns:
            JSON with paginated query logs
        """
        try:
            # Get current user from request context
            current_user = g.current_user
            
            # Get query parameters
            page = request.args.get('page', 1, type=int)
            per_page = min(request.args.get('per_page', 20, type=int), 100)
            user_id_filter = request.args.get('user_id', type=int)
            question_type = request.args.get('question_type', type=str)
            search = request.args.get('search', type=str)
            sort_by = request.args.get('sort_by', 'created_at', type=str)
            sort_order = request.args.get('sort_order', 'desc', type=str)
            start_date = request.args.get('start_date', type=str)
            end_date = request.args.get('end_date', type=str)
            
            # Get database session
            db = get_db_session()
            
            # Build query
            query = db.query(QueryLog)
            
            # Permission check: Regular users can only see their own logs
            user_role = current_user.role if current_user.role else 'user'
            if user_role != 'admin':
                query = query.filter(QueryLog.user_id == current_user.id)
            else:
                # Admins can filter by user_id if provided
                if user_id_filter:
                    query = query.filter(QueryLog.user_id == user_id_filter)
            
            # Apply filters
            if question_type:
                query = query.filter(QueryLog.question_type == question_type)
            
            if search:
                # Search in question text (case-insensitive)
                search_pattern = f"%{search}%"
                query = query.filter(
                    or_(
                        QueryLog.question.ilike(search_pattern),
                        QueryLog.answer.ilike(search_pattern)
                    )
                )
            
            if start_date:
                from datetime import datetime
                start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                query = query.filter(QueryLog.created_at >= start_dt)
            
            if end_date:
                from datetime import datetime
                end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
                query = query.filter(QueryLog.created_at <= end_dt)
            
            # Apply sorting
            valid_sort_fields = [
                'created_at', 'time_total_ms', 'time_classification_ms',
                'time_retrieval_ms', 'time_llm_response_ms', 'question_type'
            ]
            if sort_by not in valid_sort_fields:
                sort_by = 'created_at'
            
            sort_column = getattr(QueryLog, sort_by)
            if sort_order == 'asc':
                query = query.order_by(asc(sort_column))
            else:
                query = query.order_by(desc(sort_column))
            
            # Get total count before pagination
            total_count = query.count()
            
            # Apply user join for admins BEFORE pagination
            if user_role == 'admin':
                from src.rag_knowledge_base.auth.models import User
                query = query.join(User, QueryLog.user_id == User.id)
            
            # Apply pagination AFTER join
            offset = (page - 1) * per_page
            query = query.offset(offset).limit(per_page)
            
            # Execute query with eager loading to avoid N+1 queries
            # This loads the user relationship in a single query
            if user_role == 'admin':
                from sqlalchemy.orm import joinedload
                logs = query.options(joinedload(QueryLog.user)).all()
            else:
                logs = query.all()
            
            # Convert to dictionaries
            if user_role == 'admin':
                logs_data = []
                for log in logs:
                    log_dict = log.to_dict()
                    log_dict['user'] = {
                        'id': log.user.id,
                        'username': log.user.username,
                        'email': log.user.email
                    }
                    logs_data.append(log_dict)
            else:
                # For regular users, no need to join user table
                logs_data = [log.to_dict() for log in logs]
            
            # Calculate pagination metadata
            total_pages = (total_count + per_page - 1) // per_page
            
            return jsonify({
                'logs': logs_data,
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total_count': total_count,
                    'total_pages': total_pages,
                    'has_next': page < total_pages,
                    'has_prev': page > 1
                },
                'filters': {
                    'user_id': user_id_filter,
                    'question_type': question_type,
                    'search': search,
                    'start_date': start_date,
                    'end_date': end_date
                },
                'sorting': {
                    'sort_by': sort_by,
                    'sort_order': sort_order
                }
            })
            
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"❌ Error in /logs/queries: {error_details}")
            return jsonify({"error": str(e)}), 500
    
    @app.route('/logs/queries/<int:log_id>', methods=['GET'])
    @require_auth
    def get_query_log_detail(log_id):
        """
        Get detailed information for a specific query log
        
        Args:
            log_id: ID of the query log
            
        Returns:
            JSON with detailed query log information
        """
        try:
            current_user = g.current_user
            db = get_db_session()
            
            # Get the log
            log = db.query(QueryLog).filter(QueryLog.id == log_id).first()
            
            if not log:
                return jsonify({"error": "Query log not found"}), 404
            
            # Permission check: Regular users can only see their own logs
            user_role = current_user.role if current_user.role else 'user'
            if user_role != 'admin' and log.user_id != current_user.id:
                return jsonify({"error": "Unauthorized"}), 403
            
            log_data = log.to_dict()
            
            # Add user information
            from src.rag_knowledge_base.auth.models import User
            user = db.query(User).filter(User.id == log.user_id).first()
            if user:
                log_data['user'] = {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email
                }
            
            return jsonify(log_data)
            
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"❌ Error in /logs/queries/{log_id}: {error_details}")
            return jsonify({"error": str(e)}), 500
    
    @app.route('/logs/activities', methods=['GET'])
    @require_auth
    def get_activity_logs():
        """
        Get activity logs with pagination, filtering, and sorting
        
        Query Parameters:
            - page: Page number (default: 1)
            - per_page: Items per page (default: 20, max: 100)
            - user_id: Filter by user ID (admins only)
            - activity_type: Filter by activity type
            - activity_category: Filter by activity category
            - status: Filter by status
            - sort_by: Field to sort by (default: created_at)
            - sort_order: Sort order (asc, desc) (default: desc)
            - start_date: Filter logs after this date (ISO format)
            - end_date: Filter logs before this date (ISO format)
        
        Returns:
            JSON with paginated activity logs
        """
        try:
            current_user = g.current_user
            
            # Only admins can view activity logs
            user_role = current_user.role if current_user.role else 'user'
            if user_role != 'admin':
                return jsonify({"error": "Unauthorized. Admin access required."}), 403
            
            # Get query parameters
            page = request.args.get('page', 1, type=int)
            per_page = min(request.args.get('per_page', 20, type=int), 100)
            user_id_filter = request.args.get('user_id', type=int)
            activity_type = request.args.get('activity_type', type=str)
            activity_category = request.args.get('activity_category', type=str)
            status = request.args.get('status', type=str)
            sort_by = request.args.get('sort_by', 'created_at', type=str)
            sort_order = request.args.get('sort_order', 'desc', type=str)
            start_date = request.args.get('start_date', type=str)
            end_date = request.args.get('end_date', type=str)
            
            # Get database session
            db = get_db_session()
            
            # Build query
            query = db.query(ActivityLog)
            
            # Apply filters
            if user_id_filter:
                query = query.filter(ActivityLog.user_id == user_id_filter)
            
            if activity_type:
                query = query.filter(ActivityLog.activity_type == activity_type)
            
            if activity_category:
                query = query.filter(ActivityLog.activity_category == activity_category)
            
            if status:
                query = query.filter(ActivityLog.status == status)
            
            if start_date:
                from datetime import datetime
                start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                query = query.filter(ActivityLog.created_at >= start_dt)
            
            if end_date:
                from datetime import datetime
                end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
                query = query.filter(ActivityLog.created_at <= end_dt)
            
            # Apply sorting
            valid_sort_fields = ['created_at', 'activity_type', 'activity_category', 'status']
            if sort_by not in valid_sort_fields:
                sort_by = 'created_at'
            
            sort_column = getattr(ActivityLog, sort_by)
            if sort_order == 'asc':
                query = query.order_by(asc(sort_column))
            else:
                query = query.order_by(desc(sort_column))
            
            # Get total count before pagination
            total_count = query.count()
            
            # Apply pagination
            offset = (page - 1) * per_page
            query = query.offset(offset).limit(per_page)
            
            # Execute query
            logs = query.all()
            
            # Convert to dictionaries
            logs_data = [log.to_dict() for log in logs]
            
            # Add user information
            from src.rag_knowledge_base.auth.models import User
            for log_data in logs_data:
                if log_data['user_id']:
                    user = db.query(User).filter(User.id == log_data['user_id']).first()
                    if user:
                        log_data['user'] = {
                            'id': user.id,
                            'username': user.username,
                            'email': user.email
                        }
            
            # Calculate pagination metadata
            total_pages = (total_count + per_page - 1) // per_page
            
            return jsonify({
                'logs': logs_data,
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total_count': total_count,
                    'total_pages': total_pages,
                    'has_next': page < total_pages,
                    'has_prev': page > 1
                },
                'filters': {
                    'user_id': user_id_filter,
                    'activity_type': activity_type,
                    'activity_category': activity_category,
                    'status': status,
                    'start_date': start_date,
                    'end_date': end_date
                },
                'sorting': {
                    'sort_by': sort_by,
                    'sort_order': sort_order
                }
            })
            
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"❌ Error in /logs/activities: {error_details}")
            return jsonify({"error": str(e)}), 500
    
    @app.route('/logs/stats', methods=['GET'])
    @require_auth
    def get_log_stats():
        """
        Get statistics about query logs
        
        Returns:
            JSON with statistics (query counts, average times, etc.)
        """
        try:
            current_user = g.current_user
            db = get_db_session()
            
            # Build query based on user role
            query = db.query(QueryLog)
            user_role = current_user.role if current_user.role else 'user'
            if user_role != 'admin':
                query = query.filter(QueryLog.user_id == current_user.id)
            
            # Get counts by question type
            from sqlalchemy import func
            
            # Build base query for stats
            question_type_query = db.query(
                QueryLog.question_type,
                func.count(QueryLog.id).label('count')
            )
            if user_role != 'admin':
                question_type_query = question_type_query.filter(QueryLog.user_id == current_user.id)
            question_type_stats = question_type_query.group_by(QueryLog.question_type).all()
            
            # Get average timing statistics
            avg_query = db.query(
                func.avg(QueryLog.time_classification_ms).label('avg_classification'),
                func.avg(QueryLog.time_retrieval_ms).label('avg_retrieval'),
                func.avg(QueryLog.time_llm_response_ms).label('avg_llm'),
                func.avg(QueryLog.time_total_ms).label('avg_total')
            )
            if user_role != 'admin':
                avg_query = avg_query.filter(QueryLog.user_id == current_user.id)
            avg_times = avg_query.first()
            
            # Get total query count
            total_queries = query.count()
            
            # Get template vs RAG response counts
            template_count = query.filter(QueryLog.is_template_response == True).count()
            rag_count = query.filter(QueryLog.is_template_response == False).count()
            
            # Build question types dict, handling None values
            question_types_dict = {}
            for qt, count in question_type_stats:
                key = qt if qt is not None else 'unknown'
                question_types_dict[key] = count
            
            return jsonify({
                'total_queries': total_queries,
                'response_types': {
                    'template': template_count,
                    'rag': rag_count
                },
                'question_types': question_types_dict,
                'average_timings': {
                    'classification_ms': float(avg_times.avg_classification) if avg_times.avg_classification else 0,
                    'retrieval_ms': float(avg_times.avg_retrieval) if avg_times.avg_retrieval else 0,
                    'llm_response_ms': float(avg_times.avg_llm) if avg_times.avg_llm else 0,
                    'total_ms': float(avg_times.avg_total) if avg_times.avg_total else 0
                }
            })
            
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"❌ Error in /logs/stats: {error_details}")
            return jsonify({"error": str(e)}), 500

