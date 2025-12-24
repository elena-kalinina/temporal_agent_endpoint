@workflow.defn
class ConversationalAgentWorkflowStateful:
    """
    A long-running conversational agent workflow that maintains history
    and uses tools to answer questions over multiple turns.
    """
    def __init__(self) -> None:
        self.history: List[Message] = []
        self.system_prompt: str = system_prompt_reference
        self.is_processing: bool = False
        self.exit: bool = False
        self.new_message_event = asyncio.Event()

    def _format_history_for_llm(self) -> str:
        """Formats the conversation history into a single string for the LLM prompt."""
        formatted_string = "Conversation History:\n"
        for msg in self.history:
            if msg.role == "user":
                formatted_string += f"Human: {msg.content}\n"
            elif msg.role == "assistant":
                # This includes the final answers and the "thoughts" before a tool call
                formatted_string += f"AI: {msg.content}\n"
            elif msg.role == "tool":
                formatted_string += f"Observation: {msg.content}\n"
        # The prompt for the AI to generate the next response
        formatted_string += "\nAI:"
        return formatted_string

    @workflow.run
    async def run(self) -> List[Message]:
        """
        The main run method that orchestrates the conversation.
        It waits for user messages via a signal and runs the agentic loop.
        """
        workflow.logger.info("Conversational Agent Workflow started.")
        system_message = Message(role="system", content=self.system_prompt)
        self.history.append(system_message)

        while not self.exit:
            # Wait until a new message signal is received
            await self.new_message_event.wait()
            self.new_message_event.clear() # Reset the event for the next turn

            if self.exit:
                break

            self.is_processing = True

            # === Start of the Agentic Loop (from your original code) ===
            max_steps = 5
            for i in range(max_steps):
                # The prompt now includes the full conversation history
                current_prompt = self._format_history_for_llm() # TODO parametrize for Azure vs GCP

                llm_result_dict: Dict = await workflow.execute_activity(
                    "MyCustomGCPCall",
                    # Pass the whole history for context
                    LLMParams(prompt=current_prompt, history=self.history),
                    start_to_close_timeout=timedelta(seconds=60),
                )
                llm_result = LLMResponse(**llm_result_dict)

                # Store the AI's thought process or final answer
                assistant_message = Message(role="assistant", content=llm_result.content)
                self.history.append(assistant_message)

                if llm_result.is_final_answer:
                    workflow.logger.info("Agent reached a final answer for this turn.")
                    break # Exit the agentic loop for this turn

                if llm_result.tool_to_call:
                    tool_name = llm_result.tool_to_call
                    workflow.logger.info(f"Calling tool: {tool_name}")

                    # We pass llm_result to the tool activity in case it needs the args
                    tool_output: ToolResult = await workflow.execute_activity(
                        tool_name,
                        llm_result,
                        start_to_close_timeout=timedelta(seconds=120),
                    )
                    # Store the tool's observation in the history
                    tool_message = Message(role="tool", content=tool_output.output)
                    self.history.append(tool_message)
                else:
                    # If no tool call and not a final answer, the loop will continue
                    # with the new history, allowing the AI to chain thoughts.
                    workflow.logger.info("No tool call, continuing thought process.")

            else: # This 'else' belongs to the 'for' loop
                # This block runs if the for loop completes without a 'break'
                timeout_text = "Agent could not reach a final answer within max steps."
                timeout_message = Message(role="assistant", content=timeout_text)
                self.history.append(timeout_message)
            # === End of the Agentic Loop ===

            self.is_processing = False # Ready for the next user message

        workflow.logger.info("Conversation has ended.")
        return self.history

    @workflow.signal
    async def add_user_message(self, message: str) -> None:
        """Signal: Adds a new user message to the history and wakes up the run loop."""
        if self.is_processing:
            workflow.logger.warning("Agent is busy. Ignoring new message for now.")
            # In a real app, you might queue this or return an error.
            return
        user_message = Message(role="user", content=message)
        self.history.append(user_message)
        self.new_message_event.set() # Signal the run loop to continue

    @workflow.signal
    async def end_conversation(self) -> None:
        """Signal: Gracefully ends the conversation."""
        self.exit = True
        self.new_message_event.set() # Wake up the loop to check the exit condition

    @workflow.query
    def get_history(self) -> List[Message]:
        """Query: Returns the full conversation history."""
        return self.history

    @workflow.query
    def is_agent_processing(self) -> bool:
        """Query: Checks if the agent is currently working on a response."""
        return self.is_processing