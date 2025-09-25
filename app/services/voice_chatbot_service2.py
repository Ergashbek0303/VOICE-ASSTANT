import os
from datetime import datetime
from datetime import timedelta

from uuid import uuid4
from logging import getLogger
from services.conversation_service import ConversationService
logger = getLogger(__name__)

SHORT_DELAY = 0.5
LONG_DELAY = 10

class VoicechatWrapperService:
    _instances = {}

    def __new__(cls, *args, microphone_id: str = None, **kwargs):
        if microphone_id is None:
            raise ValueError("microphone_id must be provided")
        if microphone_id not in cls._instances:
            instance = super(VoicechatWrapperService, cls).__new__(cls)
            cls._instances[microphone_id] = instance
        return cls._instances[microphone_id]

    
    def __init__(self, *args, microphone_id: str = None, **kwargs):
        if hasattr(self, "_initialized") and self._initialized:
            return
        if microphone_id is None:
            raise ValueError("microphone_id must be provided")
        self._initialized = True
        self.microphone_id = microphone_id
        self.recordings_base_dir = f"recordings/{microphone_id}"
        if not os.path.exists(self.recordings_base_dir):
            os.makedirs(self.recordings_base_dir)
        
        self.conversations = []
        self.conversation_processing = False
        self.currenct_conversation_id = None

    def wakeup(self):
        new_conv = False
        continue_conv = False

        if len(self.conversations) == 0:
            new_conv = True
        else :
            last_conv_id = self.conversations[-1]
            last_conv = ConversationService(conversation_id=last_conv_id, base_dir=self.recordings_base_dir, microphone_id=self.microphone_id)
            print(f"last_conv_id: {last_conv_id}", last_conv)
            delta = datetime.now() - last_conv.get_last_processed_at()
            last_conv.current_part_index += 1
            if delta > timedelta(seconds=LONG_DELAY):
                new_conv = True
            elif delta > timedelta(seconds=SHORT_DELAY):
                continue_conv = True
        
        if new_conv:
            conversation_id = str(uuid4())
            self.conversations.append(conversation_id)
            new_conversation = ConversationService(conversation_id=conversation_id, base_dir=self.recordings_base_dir, microphone_id=self.microphone_id)
            new_conversation.set_last_processed_at()
            new_conversation.current_part_index += 1
            return conversation_id
        elif continue_conv:
            return self.conversations[-1]
        else :
            return None

    async def silence(self):
        if len(self.conversations) == 0:
            return

        last_conv_id = self.conversations[-1]
        last_conv = ConversationService(conversation_id=last_conv_id, base_dir=self.recordings_base_dir, microphone_id=self.microphone_id)
        print(f"last_conv_id: {last_conv_id}", last_conv)
        await last_conv.silence()

        return last_conv_id




    async def add_file(self, file_content: bytes) :
        if len(self.conversations) == 0:
            return
        else :
            conversation_id = self.conversations[-1]
            conv_service = ConversationService(conversation_id=conversation_id, base_dir=self.recordings_base_dir, microphone_id=self.microphone_id)
        
        await conv_service.add_file(file_content)
    

    async def stop_conversation(self):
        if len(self.conversations) == 0:
            return
        conversation_id = self.conversations[-1]
        conv_service = ConversationService(conversation_id=conversation_id, base_dir=self.recordings_base_dir, microphone_id=self.microphone_id)
        await conv_service.stop_conversation()