"""
图数据库数据准备模块
"""

import logging
import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from neo4j import GraphDatabase
from langchain_core.documents import Document

logger = logging.getLogger(__name__)

@dataclass
class GraphNode:
    """图节点数据结构"""
    node_id:str
    labels:List[str]
    name:str
    properties:Dict[str,Any]

@dataclass
class GraphRelation:
    """图关系数据结构"""
    """图关系数据结构"""
    start_node_id: str
    end_node_id: str
    relation_type: str
    properties: Dict[str, Any]

class GraphDataPreparationModule:
    """图数据库数据准备模块 - 从Neo4j读取数据并转换为文档"""
    def __init__(self, uri: str="bolt://127.0.0.1:7687", user: str="neo4j", password: str="woshiliwei0*Q", database: str = "neo4j"):
        """
        初始化图数据库连接
        
        Args:
            uri: Neo4j连接URI
            user: 用户名
            password: 密码
            database: 数据库名称
        """
        self.uri = uri
        self.user = user
        self.password = password
        self.database = database
        self.driver = None
        self.documents: List[Document] = []
        self.chunks: List[Document] = []
        # 实体节点
        self.diseases: List[GraphNode] = []
        self.drugs: List[GraphNode] = []
        self.symptoms: List[GraphNode] = []
        self.checks:List[GraphNode] = []
        self.cures:List[GraphNode] = []
        self.departments:List[GraphNode] = []
        self.foods:List[GraphNode] = []
        self.producers:List[GraphNode] = []
        # 关系
        self.acompany_with: Dict[str,List[str]] = {}
        self.belongs_to: Dict[str,List[str]] = {}
        self.common_drug: Dict[str,List[str]] = {}
        self.recommand_drug: Dict[str,List[str]] = {}
        self.has_symptom: Dict[str,List[str]] = {}
        self.cure_way: Dict[str,List[str]] = {}
        self.do_eat: Dict[str,List[str]] = {}
        self.no_eat: Dict[str,List[str]] = {}
        self.recommand_eat: Dict[str,List[str]] = {}
        self.drugs_of: Dict[str,List[str]] = {}
        self.need_check: Dict[str,List[str]] = {}
        
        
        self._connect()

    def _connect(self):
        """建立Neo4j连接"""
        try:
            self.driver = GraphDatabase.driver(
                self.uri, 
                auth=(self.user, self.password),
                database=self.database
            )
            logger.info(f"已连接到Neo4j数据库: {self.uri}")
            
            # 测试连接
            with self.driver.session() as session:
                result = session.run("RETURN 1 as test")
                test_result = result.single()
                if test_result:
                    logger.info("Neo4j连接测试成功")
                    
        except Exception as e:
            logger.error(f"连接Neo4j失败: {e}")
            raise

    def close(self):
            """关闭数据库连接"""
            if hasattr(self, 'driver') and self.driver:
                self.driver.close()
                logger.info("Neo4j连接已关闭")


    def load_graph_data(self) -> Dict[str,Any]:
        """
        从Neo4j加载医疗知识图谱数据
        适配：Disease, Symptom, Drug, Food 等节点
        """
        logger.info("正在从Neo4j加载医疗图谱数据...")
        
        with self.driver.session() as session:
            # 调试：先查一下到底有没有 Disease 节点

            '''count_res = session.run("MATCH (n:Disease) RETURN count(n) as c").single()
            logger.info(f"数据库中共有 {count_res['c']} 个 Disease 节点")'''
            

            # 标签与类属性的映射关系
            node_map = {
                "Disease": "diseases",
                "Drug": "drugs",
                "Symptom": "symptoms",
                "Check": "checks",
                "Cure": "cures",
                "Department": "departments",
                "Food": "foods",
                "Producer": "producers"
            }

            for label, attr_name in node_map.items():
                query = f"MATCH (n:{label}) RETURN elementId(n) as node_id, n.name as name, labels(n) as labels, properties(n) as props"
                result = session.run(query)
                
                # 动态赋值给对应的 self 变量
                nodes = [
                    GraphNode(node_id=str(r["node_id"]), name=r["name"], labels=r["labels"], properties=r["props"])
                    for r in result
                ]
                setattr(self, attr_name, nodes)
                print(f"已加载 {label} 节点: {len(nodes)}个")

           

            


        # 关系加载部分的统计逻辑（建议在循环结束后统计）
        # 或者你可以定义一个 helper 函数来计算边数
        def count_edges(rel_dict):
            return sum(len(targets) for targets in rel_dict.values())


        # === 修改后的 Return ===
        return {
            # 实体数量
            'node_counts': {
                'diseases': len(self.diseases),
                'drugs': len(self.drugs),
                'symptoms': len(self.symptoms),
                'checks': len(self.checks),
                'cures': len(self.cures),
                'departments': len(self.departments),
                'foods': len(self.foods),
                'producers': len(self.producers),
            },
            
        }

    

    def build_medical_documents(self) -> List[Document]:
        """
        构建全量医疗知识图谱文档。
        将节点自身的属性与图谱中的关系网络（11种关系）合并到一个文档中。
        
        Returns:
            List[Document]: 包含丰富上下文的文档列表
        """
        logger.info("正在构建医疗图谱文档（融合实体与关系数据）...")
        
        documents = []

        # 1. 定义需要处理的节点类型列表 (对应类属性名)
        # 格式: (属性名, 中文类别名)
        node_categories = [
            ("diseases", "疾病"),
            ("drugs", "药物"),
            ("symptoms", "症状"),
            ("check", "检查项目"),
            ("cure", "治疗方案"),
            ("department", "科室"),
            ("food", "食物"),
            ("producer", "生产商")
        ]

        # 2. 定义关系映射配置 (属性名 -> 可读描述)
        # 这里利用之前加载好的关系字典 self.acompany_with 等
        relation_config = {
            "acompany_with": "并发症/伴随疾病",
            "belongs_to": "所属科室/类别",
            "common_drug": "常用药物",
            "recommand_drug": "推荐药物",
            "has_symptom": "临床症状",
            "cure_way": "治疗方式",
            "do_eat": "宜食食物",
            "no_eat": "忌食/禁忌食物",
            "recommand_eat": "推荐食谱",
            "drugs_of": "生产药品",     # 对应 Producer -> Drug
            "need_check": "所需检查"
        }

        total_nodes = 0
        
        # 3. 遍历所有类型的实体列表
        for attr_name, category_cn in node_categories:
            # 获取对应的节点列表，例如 self.diseases
            nodes_list = getattr(self, attr_name, [])
            
            for node in nodes_list:
                try:
                    # --- A. 构建头部与基础属性 ---
                    content_parts = [f"# {node.name}"]
                    content_parts.append(f"**类型**: {category_cn}")
                    
                    # 动态添加节点自身的 properties (例如 desc, density 等)
                    if node.properties:
                        content_parts.append("\n## 基本属性")
                        for k, v in node.properties.items():
                            # 过滤掉一些无意义的字段
                            if k not in ['name', 'id'] and v: 
                                content_parts.append(f"- **{k}**: {v}")

                    # --- B. 构建关系信息 (核心增强) ---
                    # 遍历所有关系字典，检查当前节点是否是关系的“起点”
                    # 注意：如果你的关系字典是双向加载的，这里会非常丰富；如果是单向的，建议在加载时做双向处理
                    relations_found = []
                    
                    for rel_attr, rel_desc in relation_config.items():
                        # 获取关系字典，例如 self.do_eat
                        rel_dict = getattr(self, rel_attr, {})
                       
                        # 检查当前节点是否有此类关系
                        # rel_dict 结构: { "感冒": ["姜汤", "白粥"] }
                        if node.name in rel_dict:
                            targets = rel_dict[node.name]
                            if targets:
                                # 将列表转换为逗号分隔字符串
                                target_str = ", ".join(targets)
                                relations_found.append(f"- **{rel_desc}**: {target_str}")

                    # 如果发现了关系，添加到文档中
                    if relations_found:
                        content_parts.append("\n## 关联知识")
                        content_parts.extend(relations_found)

                    # --- C. 组合最终文档 ---
                    full_content = "\n".join(content_parts)
                    
                    doc = Document(
                        page_content=full_content,
                        metadata={
                            "node_id": node.node_id,
                            "node_name": node.name,
                            "node_type": category_cn, # 使用中文便于后续筛选
                            "source": "medical_knowledge_graph",
                            "has_relations": len(relations_found) > 0
                        }
                    )
                    documents.append(doc)
                    total_nodes += 1

                except Exception as e:
                    logger.warning(f"构建文档失败: {node.name}, 错误: {str(e)}")
                    continue

        self.documents = documents
        logger.info(f"文档构建完成，共生成 {len(documents)} 个文档。")
        return documents
    # 测试查询接口
    '''def answer_question(self, entity_name: str, question_type: str):
        if question_type == "治疗药物":
            # 利用 load_medical_data 中构建的映射
            drugs = self.disease_to_drug.get(entity_name, [])
            return f"{entity_name} 常用的药物有：{', '.join(drugs)}"
        
        elif question_type == "疾病描述":
            # 从加载好的 disease 节点列表中查找
            disease_node = next((d for d in self.diseases if d.name == entity_name), None)
            return disease_node.properties.get('desc', "暂无描述")'''
        
    def answer_question(self, entity_name: str, question_type: str):
        """
        实时查询接口：每次调用时才访问数据库
        """
        with self.driver.session() as session:
            if question_type == "治疗药物":
                # 对应图片中的 recommand_drug 关系
                # 使用参数化查询 ($name) 防止注入，提高效率
                query = """
                MATCH (d:Disease {name: $name})-[:recommand_drug]->(dr:Drug)
                RETURN dr.name as drug_name
                """
                result = session.run(query, name=entity_name)
                drugs = [record["drug_name"] for record in result]
                
                if drugs:
                    return f"{entity_name} 的推荐药物有：{', '.join(drugs)}"
                return f"抱歉，未找到 {entity_name} 的药物推荐信息。"

            elif question_type == "疾病描述":
                # 对应图片中的 properties: desc
                query = """
                MATCH (d:Disease {name: $name})
                RETURN d.desc as description
                """
                result = session.run(query, name=entity_name)
                record = result.single()
                
                if record and record["description"]:
                    return f"{entity_name} 的疾病描述为：{record['description']}"
                return f"抱歉，库中没有关于 {entity_name} 的描述。"
            
            elif question_type == "检查项目":
                # 对应图片中的 need_check 关系
                query = """
                MATCH (d:Disease {name: $name})-[:need_check]->(c:Check)
                RETURN c.name as check_name
                """
                result = session.run(query, name=entity_name)
                checks = [record["check_name"] for record in result]
                return f"{entity_name} 需要做的检查包括：{', '.join(checks)}" if checks else "暂无检查建议。"

        return "暂不支持该类型的查询。"
    
    
    
    def document_chunk(self, chunk_size: int = 500, chunk_overlap: int = 50) -> List[Document]:
        """
        对文档进行分块处理
        
        Args:
            chunk_size: 分块大小
            chunk_overlap: 重叠大小
            
        Returns:
            分块后的文档列表
        """
        logger.info(f"正在进行文档分块，块大小: {chunk_size}, 重叠: {chunk_overlap}")

        if not self.documents:
            raise ValueError("请先构建文档")
        
        chunks = []
        chunk_id = 0
        
        for doc in self.documents:
            content = doc.page_content
            
            # 简单的按长度分块
            if len(content) <= chunk_size:
                # 内容较短，不需要分块
                chunk = Document(
                    page_content=content,
                    metadata={
                        **doc.metadata,
                        "chunk_id": f"{doc.metadata['node_id']}_chunk_{chunk_id}",
                        "parent_id": doc.metadata["node_id"],
                        "chunk_index": 0,
                        "total_chunks": 1,
                        "chunk_size": len(content),
                        "doc_type": "chunk"
                    }
                )
                chunks.append(chunk)
                chunk_id += 1
            else:
                # 按章节分块（基于标题）
                sections = content.split('\n## ')
                if len(sections) <= 1:
                    # 没有二级标题，按长度强制分块
                    total_chunks = (len(content) - 1) // (chunk_size - chunk_overlap) + 1
                    
                    for i in range(total_chunks):
                        start = i * (chunk_size - chunk_overlap)
                        end = min(start + chunk_size, len(content))
                        
                        chunk_content = content[start:end]
                        
                        chunk = Document(
                            page_content=chunk_content,
                            metadata={
                                **doc.metadata,
                                "chunk_id": f"{doc.metadata['node_id']}_chunk_{chunk_id}",
                                "parent_id": doc.metadata["node_id"],
                                "chunk_index": i,
                                "total_chunks": total_chunks,
                                "chunk_size": len(chunk_content),
                                "doc_type": "chunk"
                            }
                        )
                        chunks.append(chunk)
                        chunk_id += 1
                else:
                    # 按章节分块
                    total_chunks = len(sections)
                    for i, section in enumerate(sections):
                        if i == 0:
                            # 第一个部分包含标题
                            chunk_content = section
                        else:
                            # 其他部分添加章节标题
                            chunk_content = f"## {section}"
                        
                        chunk = Document(
                            page_content=chunk_content,
                            metadata={
                                **doc.metadata,
                                "chunk_id": f"{doc.metadata['node_id']}_chunk_{chunk_id}",
                                "parent_id": doc.metadata["node_id"],
                                "chunk_index": i,
                                "total_chunks": total_chunks,
                                "chunk_size": len(chunk_content),
                                "doc_type": "chunk",
                                "section_title": section.split('\n')[0] if i > 0 else "主标题"
                            }
                        )
                        chunks.append(chunk)
                        chunk_id += 1
        
        self.chunks = chunks
        logger.info(f"文档分块完成，共生成 {len(chunks)} 个块")
        return chunks
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        获取医疗图谱数据的统计信息
        
        Returns:
            包含疾病、药物、文档和切片统计信息的字典
        """
        # 1. 基础数量统计
        stats = {
            'total_diseases': len(self.diseases),
            'total_drugs': len(self.drugs),
            'total_symptoms': len(self.symptoms),
            'total_documents': len(self.documents),
            'total_chunks': len(self.chunks)
        }
        
        if self.documents:
            # 2. 医疗维度分类统计
            categories = {}    # 疾病科室/分类
            cured_probs = {}   # 治愈概率分布
            content_lengths = []
            
            for doc in self.documents:
                meta = doc.metadata
                
                # 统计科室分类 (对应 metadata 中的 category)
                cat = meta.get('category', '未知')
                categories[cat] = categories.get(cat, 0) + 1
                
                # 统计治愈概率分布 (对应图片中的 cured_prob)
                prob = meta.get('cured_prob', '未知')
                cured_probs[prob] = cured_probs.get(prob, 0) + 1
                
                # 收集内容长度用于计算平均值
                content_lengths.append(meta.get('content_length', len(doc.page_content)))
            
            # 3. 更新统计字典
            stats.update({
                'category_distribution': categories,
                'cured_probability_distribution': cured_probs,
                'avg_disease_doc_length': sum(content_lengths) / len(content_lengths) if content_lengths else 0,
                'avg_chunk_size': sum(chunk.metadata.get('chunk_size', len(chunk.page_content)) 
                                      for chunk in self.chunks) / len(self.chunks) if self.chunks else 0
            })
        
        return stats
    
    def __del__(self):
        """析构函数，确保关闭连接"""
        self.close() 





if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    print("===开始测试neo4j连接===")

    neo4j_module = GraphDataPreparationModule()
    neo4j_module.load_graph_data()
    neo4j_module.build_medical_documents()
    neo4j_module.document_chunk()
    # 获取统计数据
    data_stats = neo4j_module.get_statistics()
    
    print("\n=== 医疗图谱数据统计 ===")
    print(f"疾病总数: {data_stats['total_diseases']}")
    print(f"治愈概率分布: {data_stats.get('cured_probability_distribution')}")
    print(f"平均文档长度: {data_stats.get('avg_disease_doc_length'):.2f} 字符")
    print("========================\n")
    '''response = neo4j_module.answer_question("非酒精性脂肪性肝病","疾病描述")
    print(response)'''
    print(f"    疾病数量：{data_stats.get('total_diseases',0)}")
    print(f"    药物数量：{data_stats.get('total_drugs',0)}")
    print(f"    症状数量：{data_stats.get('total_symptoms',0)}")
    print(f"    文档数量：{data_stats.get('total_documents',0)}")
    print(f"    文本块数：{data_stats.get('total_chunks',0)}")

    print("===测试完成，成功连接neo4j===")