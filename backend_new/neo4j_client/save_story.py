from neo4j import GraphDatabase
import os
from datetime import datetime
import uuid

url = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
usr = os.getenv("NEO4J_USER", "neo4j")
psw = os.getenv("NEO4J_PASSWORD", "")
kg = os.getenv("NEO4J_DATABASE", "neo4j")

def save_story_content_locally(user_id: str, story_text: str, story_title: str) -> str:
    """
    最简单：按 ./stories/{user_id}/{story_title}.txt 保存（会覆盖同名）
    """
    user_folder = f"./stories/{user_id}"
    os.makedirs(user_folder, exist_ok=True)
    file_path = os.path.join(user_folder, f"{story_title}.txt")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(story_text)
    return file_path

def save_story_to_neo4j(user_id: str, story_id: str, story_title: str, file_path: str, world_name: str,
                        created_at: str = None, summary: str = "") -> None:
    """
    写入最基本的元数据，并建立关系：
    (User)-[:CREATED]->(Story)-[:BELONGS_TO]->(World)
    """
    if created_at is None:
        created_at = datetime.utcnow().isoformat() + "Z"

    driver = GraphDatabase.driver(url, auth=(usr, psw))
    cypher = """
    MERGE (u:User {id: $user_id})
    MERGE (w:World {name: $world_name})
    CREATE (s:Story {
        id: $story_id,
        title: $story_title,
        file_path: $file_path,
        created_at: $created_at,
        summary: $summary
    })
    MERGE (u)-[:CREATED]->(s)
    MERGE (s)-[:BELONGS_TO]->(w)
    """
    try:
        with driver.session(database=kg) as session:
            session.run(cypher, {
                "user_id": user_id,
                "world_name": world_name,
                "story_id": story_id,
                "story_title": story_title,
                "file_path": file_path,
                "created_at": created_at,
                "summary": summary
            })
    finally:
        driver.close()

def create_and_link_story(user_id: str, world_name: str, story_title: str, story_text: str) -> dict:
    """
    一键：存文件 → 写 Neo4j → 返回基本信息
    """
    story_id = uuid.uuid4().hex[:8]
    created_at = datetime.utcnow().isoformat() + "Z"
    summary = story_text.strip().replace("\n", " ")[:120]

    file_path = save_story_content_locally(user_id, story_text, story_title)
    save_story_to_neo4j(
        user_id=user_id,
        story_id=story_id,
        story_title=story_title,
        file_path=file_path,
        world_name=world_name,
        created_at=created_at,
        summary=summary
    )
    return {
        "story_id": story_id,
        "title": story_title,
        "created_at": created_at,
        "summary": summary,
        "file_path": file_path,
        "world_name": world_name
    }
